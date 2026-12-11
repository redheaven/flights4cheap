"""Places to stay in a city: Google Hotels prices labelled by site, plus pre-filled searches on sites without an API."""
from __future__ import annotations

from datetime import date
from urllib.parse import quote, urlencode, urlparse

from app.i18n import tr
from app.models import Hotel, StaySearchIn
from app.presenter import money
from app.sources.google import GoogleProvider, HotelQuery, SitePrice

# Google links to these under many country domains (expedia.ca, booking.com/hotel/pt/...).
KNOWN_SITES = [("booking.", "Booking.com"), ("expedia.", "Expedia"), ("hotels.com", "Hotels.com"), ("vrbo.", "Vrbo"),
               ("airbnb.", "Airbnb"), ("agoda.", "Agoda"), ("trip.com", "Trip.com"), ("priceline.", "Priceline"),
               ("hostelworld.", "Hostelworld"), ("google.", "Google Hotels")]


def site_name(url: str) -> str:
    """Who the link belongs to: a known booking site, else the bare domain (usually the hotel's own site)."""
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return "Google Hotels"
    for needle, name in KNOWN_SITES:
        if needle in host:
            return name
    return host.removeprefix("www.")


def search_links(q: StaySearchIn) -> list[dict]:
    """The same search opened on each site. Airbnb has no public API, so this is how it gets in."""
    ci, co = q.check_in.isoformat(), q.check_out.isoformat()
    return [
        {"name": "Airbnb", "url": f"https://www.airbnb.com/s/{quote(q.city)}/homes?"
                                  + urlencode({"checkin": ci, "checkout": co, "adults": q.adults})},
        {"name": "Booking.com", "url": booking_url(q.city, q)},
        {"name": "Expedia", "url": "https://www.expedia.ca/Hotel-Search?"
                                   + urlencode({"destination": q.city, "startDate": ci, "endDate": co, "adults": q.adults})},
        {"name": "Vrbo", "url": "https://www.vrbo.com/search?"
                                + urlencode({"destination": q.city, "startDate": ci, "endDate": co, "adults": q.adults})},
    ]


def booking_url(text: str, q: StaySearchIn) -> str:
    return "https://www.booking.com/searchresults.html?" + urlencode(
        {"ss": text, "checkin": q.check_in.isoformat(), "checkout": q.check_out.isoformat(),
         "group_adults": q.adults, "no_rooms": 1, "group_children": 0})


def stay_total(h: Hotel, nights: int) -> float | None:
    if h.total:
        return h.total
    return h.price * nights if h.price else None


class StayService:
    def __init__(self, google: GoogleProvider):
        self.google = google

    @staticmethod
    def _query(q: StaySearchIn) -> HotelQuery:
        return HotelQuery(near=q.city, check_in=q.check_in, check_out=q.check_out, adults=q.adults,
                          currency=q.currency, rentals=q.rentals)

    async def search(self, q: StaySearchIn) -> dict:
        hotels = await self.google.hotels(self._query(q))
        stays = [self.view(h, q) for h in hotels]
        stays.sort(key=lambda s: s["total"] if s["total"] is not None else 1e12)
        return {"city": q.city, "nights": q.nights, "stays": stays, "links": search_links(q)}

    @staticmethod
    def view(h: Hotel, q: StaySearchIn) -> dict:
        total = stay_total(h, q.nights)
        return {
            "name": h.name, "kind": h.kind, "token": h.token, "source": site_name(h.link), "link": h.link,
            "nightly": h.price, "nightly_text": money(h.price, q.currency) if h.price else "—",
            "total": total, "total_text": money(total, q.currency) if total else "—",
            "rating": h.rating, "reviews": h.reviews, "stars": h.stars, "thumbnail": h.thumbnail,
            "amenities": list(h.amenities[:4]), "booking_url": booking_url(f"{h.name}, {q.city}", q),
        }

    async def prices(self, q: StaySearchIn, token: str) -> dict:
        """Every site's price for one property (one more Google query, so only on request)."""
        offers = await self.google.hotel_prices(self._query(q), token)
        return {"prices": [self.price_view(p, q) for p in offers]}

    @staticmethod
    def price_view(p: SitePrice, q: StaySearchIn) -> dict:
        total = p.total or (p.nightly * q.nights if p.nightly else None)
        return {"source": p.source, "link": p.link, "official": p.official,
                "nightly_text": money(p.nightly, q.currency) if p.nightly else "—",
                "total": total, "total_text": money(total, q.currency) if total else "—"}


def saved_view(s: dict) -> dict:
    nights = max(1, (date.fromisoformat(s["check_out"]) - date.fromisoformat(s["check_in"])).days)
    total = s.get("total")
    return {**s, "nights": nights, "total_text": money(total, s.get("currency", "cad")) if total else "",
            "source": s.get("source") or (site_name(s["url"]) if s.get("url") else tr("без ссылки"))}
