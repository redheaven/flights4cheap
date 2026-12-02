"""Self-transfer: two low-cost flights through a hub city, bought as separate tickets.

Ryanair and Wizz Air sell point-to-point only, so a city they don't link directly is often one stop away
through one of their bases. Each leg is its own ticket: bags are collected and checked in again and a missed
connection is the traveller's problem, hence the generous minimum gap."""
from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Protocol

from app.geo import km_between
from app.models import Leg, Offer
from app.places import Places
from app.sources import SourceQuery
from app.sources.lowcost import _city, combine_round_trips, month_window

MIN_CONNECTION = timedelta(hours=3)
MAX_CONNECTION = timedelta(hours=24)
MAX_HUBS = 4  # each hub costs a few airline requests, and Wizz takes them one per second

Itinerary = tuple[Leg, ...]


class LegSource(Protocol):
    airline: str

    async def neighbours(self, airports: list[str], start: date, end: date, currency: str) -> dict[str, set[str]]: ...

    async def flights(self, a: str, b: str, out: tuple[date, date], back: tuple[date, date] | None,
                      currency: str) -> tuple[list[Leg], list[Leg]]: ...


def price(it: Itinerary) -> float:
    return sum(leg.price for leg in it)


def minutes(it: Itinerary | None) -> int:
    if not it:
        return 0
    try:
        return int((it[-1].arrive_at - it[0].depart_at).total_seconds() // 60)
    except TypeError:  # an airport without a time zone
        return 0


def _gap(first: Leg, second: Leg) -> timedelta | None:
    try:
        return second.depart_at - first.arrive_at
    except TypeError:
        return None


def connect(firsts: list[Leg], seconds: list[Leg], min_gap: timedelta = MIN_CONNECTION,
            max_gap: timedelta = MAX_CONNECTION) -> list[Itinerary]:
    """Cheapest onward flight from the same airport for each first flight; one itinerary per departure day."""
    best: dict[date, Itinerary] = {}
    for f in firsts:
        fits = [s for s in seconds if s.origin_airport == f.destination_airport
                and (g := _gap(f, s)) is not None and min_gap <= g <= max_gap]
        if not fits:
            continue
        it = (f, min(fits, key=lambda s: s.price))
        day = f.depart_at.date()
        if day not in best or price(it) < price(best[day]):
            best[day] = it
    return list(best.values())


def pick_hubs(places: Places, origins: list[str], dests: list[str], reach_o: set[str], reach_d: set[str],
              limit: int = MAX_HUBS) -> list[str]:
    """Airports both ends fly to, shortest detour first."""
    skip = {_city(places, a) for a in origins + dests}
    hubs = {h for h in reach_o & reach_d if h not in origins and h not in dests and _city(places, h) not in skip}
    ends = [places.airport(a) for a in (origins[0], dests[0])]

    def detour(h: str) -> float:
        a = places.airport(h)
        if not (a and all(ends)):
            return float("inf")
        o, d = ends
        return km_between(o.lat, o.lon, a.lat, a.lon) + km_between(a.lat, a.lon, d.lat, d.lon)
    return sorted(hubs, key=lambda h: (detour(h), h))[:limit]


def to_offer(places: Places, out: Itinerary, back: Itinerary | None, currency: str) -> Offer:
    first, last = out[0], out[-1]
    legs = out + (back or ())
    return Offer(
        origin=_city(places, first.origin_airport), destination=_city(places, last.destination_airport),
        depart_at=first.depart_at, return_at=back[0].depart_at if back else None, price=price(legs), currency=currency,
        airline=first.airline, stops=len(out) - 1, return_stops=len(back) - 1 if back else 0,
        duration_minutes=minutes(out), return_duration_minutes=minutes(back),
        origin_airport=first.origin_airport, destination_airport=last.destination_airport,
        link=first.link, source="selftransfer", legs=legs,
    )


class SelfTransferSource:
    name = "selftransfer"

    def __init__(self, airlines: list[LegSource], places: Places, today=date.today):
        self._airlines, self._places, self._today = airlines, places, today

    async def fetch(self, q: SourceQuery) -> list[Offer]:
        # "Anywhere" would mean hubs times destinations; only a named destination is worth it.
        if not q.destination or q.direct_only:
            return []
        window = month_window(q.month, self._today(), q.date_from, q.date_to)
        if not window:
            return []
        start, end = window
        origins, dests = self._places.airports_of(q.origin), self._places.airports_of(q.destination)
        nets = await asyncio.gather(*(s.neighbours(origins + dests, start, end, q.currency) for s in self._airlines))
        # Routes are flown both ways, so where the destination flies to is also where it can be reached from.
        reach_o = {h for net in nets for a in origins for h in net.get(a, ())}
        reach_d = {h for net in nets for b in dests for h in net.get(b, ())}
        hubs = pick_hubs(self._places, origins, dests, reach_o, reach_d)
        if not hubs:
            return []

        day = timedelta(days=1)
        r_start, r_end = start + timedelta(days=q.min_nights), end + timedelta(days=q.max_nights)
        jobs = []  # (airline, a, b, dates a->b, dates b->a): each pair is asked once for both directions
        for src, net in zip(self._airlines, nets):
            for h in hubs:
                jobs += [(src, a, h, (start, end), None if q.one_way else (r_start, r_end + day))
                         for a in origins if h in net.get(a, ())]
                jobs += [(src, h, b, (start, end + day), None if q.one_way else (r_start, r_end))
                         for b in dests if h in net.get(b, ())]
            if not q.one_way:  # a direct flight one way can pair with a connection the other way
                jobs += [(src, a, b, (start, end), (r_start, r_end)) for a in origins for b in dests if b in net.get(a, ())]
        results = await asyncio.gather(*(src.flights(a, b, o, bk, q.currency) for src, a, b, o, bk in jobs))
        there = [leg for ab, _ in results for leg in ab]
        back = [leg for _, ba in results for leg in ba]

        def trips(legs: list[Leg], frm: list[str], to: list[str]) -> tuple[list[Itinerary], list[Itinerary]]:
            hub = set(hubs)
            firsts = [x for x in legs if x.origin_airport in frm and x.destination_airport in hub]
            seconds = [x for x in legs if x.origin_airport in hub and x.destination_airport in to]
            direct = [(x,) for x in legs if x.origin_airport in frm and x.destination_airport in to]
            return connect(firsts, seconds), direct

        outs, out_direct = trips(there, origins, dests)
        outs = [it for it in outs if start <= it[0].depart_at.date() <= end]
        if q.one_way:
            return [to_offer(self._places, it, None, q.currency) for it in outs]
        backs, back_direct = trips(back, dests, origins)
        pairs = combine_round_trips([(it[0].depart_at, price(it), it) for it in outs + out_direct],
                                    [(it[0].depart_at, price(it), it) for it in backs + back_direct],
                                    q.min_nights, q.max_nights)
        # Direct both ways is what the airlines' own sources already return.
        return [to_offer(self._places, o[2], b[2], q.currency) for o, b, _ in pairs if len(o[2]) + len(b[2]) > 2]
