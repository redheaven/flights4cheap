"""Pure filtering and ranking of offers against search params."""
from __future__ import annotations

from datetime import date

from app.models import Offer, SearchParams
from app.places import Places


def months_between(start: date, end: date) -> list[str]:
    months, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        months.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def matches(offer: Offer, p: SearchParams, places: Places, extra_dests: frozenset[str] = frozenset()) -> bool:
    d = offer.depart_at.date()
    if not (p.depart_from <= d <= p.depart_to):
        return False
    if p.depart_weekdays and d.weekday() not in p.depart_weekdays:
        return False

    if p.trip_type == "round_trip":
        if offer.return_at is None:
            return False
        if not (p.min_nights <= (offer.nights or 0) <= p.max_nights):
            return False
        if p.return_weekdays and offer.return_at.weekday() not in p.return_weekdays:
            return False
    elif offer.return_at is not None:
        return False

    if p.max_stops is not None and max(offer.stops, offer.return_stops) > p.max_stops:
        return False
    if p.max_duration_hours and offer.duration_minutes and offer.duration_minutes > p.max_duration_hours * 60:
        return False
    if p.max_price and offer.price > p.max_price:
        return False
    if p.airlines_include and not (offer.airlines and offer.airlines <= set(p.airlines_include)):
        return False
    if offer.airlines & set(p.airlines_exclude):
        return False

    dest = {offer.destination, offer.destination_airport}
    if p.destinations and not dest & (set(p.destinations) | extra_dests):
        return False
    if dest & set(p.exclude_destinations):
        return False
    if p.countries or p.exclude_countries:
        country = places.country_of(offer.destination)
        if p.countries and country not in p.countries:
            return False
        if country and country in p.exclude_countries:
            return False
    return True


def apply(offers: list[Offer], p: SearchParams, places: Places, extra_dests: frozenset[str] = frozenset()) -> list[Offer]:
    seen, out = set(), []
    for o in offers:
        key = (o.origin, o.destination, o.depart_at, o.return_at, o.airline, o.flight_number, o.price)
        if key in seen or not matches(o, p, places, extra_dests):
            continue
        seen.add(key)
        out.append(o)
    return sorted(out, key=lambda o: (o.price, o.depart_at))


def cheapest_per_destination(offers: list[Offer]) -> list[Offer]:
    best: dict[str, Offer] = {}
    for o in offers:
        cur = best.get(o.destination)
        if cur is None or o.price < cur.price:
            best[o.destination] = o
    return sorted(best.values(), key=lambda o: o.price)
