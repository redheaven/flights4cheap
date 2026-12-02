"""Application service: package holidays built from the cheapest flight plus a resort for the same dates."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from app.filters import cheapest_per_destination
from app.models import Hotel, Offer, TourParams
from app.operator_links import GENERIC, operator_links
from app.places import Places
from app.presenter import money, offer_view
from app.sources import SourceError
from app.sources.google import GoogleProvider, HotelQuery

# Canadian tour operators sell real packages but have no public API: link out, pre-filled where their sites allow.
OPERATORS = GENERIC


@dataclass(frozen=True)
class Package:
    offer: Offer  # flight price is per person
    hotel: Hotel
    nights: int
    adults: int

    @property
    def hotel_total(self) -> float:
        return self.hotel.total if self.hotel.total else (self.hotel.price or 0) * self.nights

    @property
    def per_person(self) -> float:
        return self.offer.price + self.hotel_total / self.adults


def pick_hotel(hotels: list[Hotel], stars: list[int] | tuple[int, ...], all_inclusive: bool) -> Hotel | None:
    """Cheapest hotel with one of the wanted star ratings; all-inclusive ones win when asked for."""
    ok = [h for h in hotels if h.price and (not stars or (h.stars or 0) in stars)]
    if all_inclusive:
        ai = [h for h in ok if any("all-inclusive" in a.lower() or "all inclusive" in a.lower() for a in h.amenities)
              or "all inclusive" in h.name.lower()]
        ok = ai or ok
    return min(ok, key=lambda h: h.total or (h.price or 0), default=None)


class TourService:
    def __init__(self, flights, google: GoogleProvider, places: Places):
        self.flights = flights  # FlightService: cheap cached fares
        self.google = google
        self.places = places
        self.sunwing = None  # SunwingDestinations: their ids for pre-filled links
        self._sunwing_ids: dict[str, dict[str, str]] = {}  # departure airport -> destination airport -> Sunwing ids

    async def _package(self, o: Offer, tp: TourParams) -> Package | None:
        city = self.places.city(o.destination)
        name = city.name if city else o.destination
        q = HotelQuery(near=f"{'all inclusive resorts' if tp.all_inclusive else 'hotels'} in {name}",
                       check_in=o.depart_at.date(), check_out=o.return_at.date(), adults=tp.adults,
                       currency=tp.currency, stars=tuple(tp.stars))
        try:
            hotel = pick_hotel(await self.google.hotels(q), tp.stars, tp.all_inclusive)
        except SourceError:
            return None
        return Package(offer=o, hotel=hotel, nights=o.nights or tp.nights, adults=tp.adults) if hotel else None

    async def find(self, tp: TourParams) -> list[Package]:
        offers = cheapest_per_destination(await self.flights.search(tp.as_search()))
        packages = [p for p in await asyncio.gather(*(self._package(o, tp) for o in offers)) if p]
        if tp.max_price_pp:
            packages = [p for p in packages if p.per_person <= tp.max_price_pp]
        await self._load_sunwing({p.offer.origin_airport or p.offer.origin for p in packages})
        return sorted(packages, key=lambda p: p.per_person)

    async def _load_sunwing(self, origins: set[str]) -> None:
        # view() is synchronous, so fetch the ids it will need here (cached for a week).
        if not self.sunwing:
            return
        todo = sorted(o for o in origins if o not in self._sunwing_ids)
        for origin, ids in zip(todo, await asyncio.gather(*(self.sunwing.ids(o) for o in todo))):
            self._sunwing_ids[origin] = ids

    def _sunwing_for(self, o: Offer) -> tuple[str, str] | None:
        """(gateway, destination ids) when Sunwing flies this route."""
        gateway = o.origin_airport or o.origin
        ids = self._sunwing_ids.get(gateway, {})
        dest = ids.get(o.destination_airport) or ids.get(o.destination)
        return (gateway, dest) if dest else None

    def view(self, p: Package, stars: tuple[int, ...] | list[int] = ()) -> dict:
        v = offer_view(p.offer, self.places, p.adults)
        cur = p.offer.currency
        v.update({
            "package": True,
            "flight_pp": p.offer.price, "flight_pp_text": money(p.offer.price, cur),
            "hotel_name": p.hotel.name, "hotel_stars": p.hotel.stars, "hotel_rating": p.hotel.rating,
            "hotel_reviews": p.hotel.reviews, "hotel_link": p.hotel.link, "hotel_thumb": p.hotel.thumbnail,
            "hotel_amenities": list(p.hotel.amenities[:4]),
            "hotel_total": p.hotel_total, "hotel_total_text": money(p.hotel_total, cur),
            "hotel_pp_text": money(p.hotel_total / p.adults, cur),
            "per_person": round(p.per_person), "per_person_text": money(p.per_person, cur),
            "total_all_text": money(p.per_person * p.adults, cur), "adults": p.adults, "nights": p.nights,
            "operator_links": [{"name": l.name, "url": l.url, "precise": l.precise, "note": l.note} for l in operator_links(
                p.offer.origin, p.offer.destination, v["city"], p.offer.depart_at.date(), p.nights, p.adults, p.hotel.name,
                stars=tuple(stars), sunwing=self._sunwing_for(p.offer))],
        })
        return v
