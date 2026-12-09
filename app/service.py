"""Application service: run searches against a price source and evaluate watches."""
from __future__ import annotations

import asyncio
import dataclasses
from dataclasses import dataclass, field
from datetime import datetime

from app import analysis, bags, filters, geo
from app.i18n import tr
from app.db import Repository
from app.models import Deal, Offer, PriceStats, SearchParams, Watch
from app.places import Places
from app.sources import PriceSource, SourceError, SourceQuery
from app.sources.fx import FixedRates, Rates

MAX_CALLS_PER_SEARCH = 80


class SearchTooBroad(ValueError):
    pass


@dataclass
class WatchResult:
    watch: Watch
    deals: list[Deal] = field(default_factory=list)
    destinations: int = 0
    error: str = ""

    @property
    def flagged(self) -> list[Deal]:
        return [d for d in self.deals if d.flagged]


class FlightService:
    def __init__(self, source: PriceSource, places: Places, repo: Repository, concurrency: int = 4, trips=None):
        self.source = source
        self.places = places
        self.repo = repo
        self.trips = trips  # TripService, optional: verifies top fares in Google Flights
        self.tours = None  # TourService, optional: package holidays for tour watches
        self.fx: Rates = FixedRates()  # live rates in production; for bag fees in other currencies
        self._sem = asyncio.Semaphore(concurrency)

    def _queries(self, p: SearchParams) -> list[SourceQuery]:
        # Only the stop filter can be pushed down to the API; the rest is filtered locally.
        months = filters.months_between(p.depart_from, p.depart_to)
        origins = list(p.origins)
        for o in p.origins:
            origins += [c for c in geo.nearby_cities(self.places, o, p.origin_radius_km) if c not in origins]
        dests: list[str | None] = list(p.destinations) or [None]
        if p.destinations and p.dest_radius_km:
            for d in p.destinations:
                dests += [c for c in geo.nearby_cities(self.places, d, p.dest_radius_km) if c not in dests]
        queries = [
            SourceQuery(origin=o, destination=d, month=m, one_way=p.trip_type == "one_way",
                        direct_only=p.max_stops == 0, currency=p.currency,
                        min_nights=p.min_nights, max_nights=p.max_nights, date_from=p.depart_from, date_to=p.depart_to)
            for o in origins for d in dests for m in months
        ]
        if len(queries) > MAX_CALLS_PER_SEARCH:
            raise SearchTooBroad(tr(
                "Слишком широкий поиск: {n} запросов к API (лимит {limit}). Сократи окно дат или количество направлений.",
                n=len(queries), limit=MAX_CALLS_PER_SEARCH))
        return queries

    async def _fetch(self, q: SourceQuery) -> list[Offer]:
        async with self._sem:
            return await self.source.fetch(q)

    async def search(self, p: SearchParams) -> list[Offer]:
        results = await asyncio.gather(*(self._fetch(q) for q in self._queries(p)), return_exceptions=True)
        offers: list[Offer] = []
        errors = []
        for r in results:
            if isinstance(r, SourceError):
                errors.append(str(r))
            elif isinstance(r, BaseException):
                raise r
            else:
                offers.extend(r)
        if errors and not offers:
            raise SourceError(errors[0])
        extra = frozenset(q.destination for q in self._queries(p) if q.destination)
        # Before filtering, so the max price and the cheapest-first order see the real cost.
        offers = await bags.with_bag_fees(offers, p.bags, self.fx, p.currency)
        return filters.apply(offers, p, self.places, extra)

    async def _run_tours(self, watch: Watch, now: datetime, record: bool) -> WatchResult:
        try:
            packages = await self.tours.find(watch.tour)
        except (SourceError, SearchTooBroad) as exc:
            return WatchResult(watch=watch, error=str(exc))
        # History tracks the per-person package price, so drops and new lows work as for flights.
        priced = [dataclasses.replace(p.offer, price=round(p.per_person)) for p in packages]
        stats = self.repo.stats(watch.id, before=now)
        deals = [dataclasses.replace(analysis.to_deal(o, stats.get(o.destination, PriceStats()), watch.alert_drop_pct),
                                     package=self.tours.view(p, watch.tour.stars))
                 for o, p in zip(priced, packages)]
        if record:
            self.repo.save_observations(watch.id, now, priced)
        return WatchResult(watch=watch, deals=analysis.rank(deals, watch.top_n), destinations=len(packages))

    async def run_watch(self, watch: Watch, now: datetime | None = None, record: bool = True) -> WatchResult:
        now = now or datetime.now()
        if watch.kind == "tours" and self.tours:
            return await self._run_tours(watch, now, record)
        try:
            offers = await self.search(watch.params)
        except (SourceError, SearchTooBroad) as exc:
            return WatchResult(watch=watch, error=str(exc))
        best = filters.cheapest_per_destination(offers)
        stats = self.repo.stats(watch.id, before=now)
        deals = [analysis.to_deal(o, stats.get(o.destination, PriceStats()), watch.alert_drop_pct) for o in best]
        if record:
            self.repo.save_observations(watch.id, now, best)
        ranked = analysis.rank(deals, watch.top_n)
        if watch.verify_top and self.trips:
            top = ranked[:watch.verify_top]
            checks = await self.trips.verify_offers([d.offer for d in top], watch.params)
            ranked = [dataclasses.replace(d, verified=v) for d, v in zip(top, checks)] + ranked[len(top):]
        return WatchResult(watch=watch, deals=ranked, destinations=len(best))
