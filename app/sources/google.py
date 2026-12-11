"""Google Flights / Google Hotels through SerpApi: real itineraries with segments, layovers and hotel prices."""
from __future__ import annotations

import json

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

import httpx

from app.i18n import tr
from app.cache import ApiCache, cache_key
from app.models import FlightResults, Hotel, Itinerary, Layover, Segment
from app.sources import SourceError

log = logging.getLogger(__name__)

API_URL = "https://serpapi.com/search.json"
ACCOUNT_URL = "https://serpapi.com/account.json"
EMPTY_RESULT_TTL = 2 * 3600  # "no flights" is worth rechecking sooner, but not on every page view


@dataclass(frozen=True)
class FlightQuery:
    origin: str
    destinations: tuple[str, ...]
    depart: date
    return_date: date | None
    adults: int = 1
    currency: str = "cad"
    max_stops: int | None = None
    min_layover: int = 120
    max_layover: int = 1440
    bags: int = 1
    exclude_conns: tuple[str, ...] = ()
    return_from: str = ""  # open jaw: the way back starts here (comma-separated airports), not at the destination


@dataclass(frozen=True)
class CalendarQuery:
    origin: str  # comma-separated airports allowed, as for flights
    destination: str
    start: date
    end: date
    nights: int | None  # None = one way
    currency: str = "cad"


@dataclass(frozen=True)
class CalendarPrice:
    outbound: date
    inbound: date | None
    price: float
    low: bool = False


@dataclass(frozen=True)
class HotelQuery:
    near: str  # free text, e.g. "Vienna International Airport"
    check_in: date
    check_out: date
    adults: int = 1
    currency: str = "cad"
    stars: tuple[int, ...] = ()  # exact star ratings; empty = any
    rentals: bool = False  # Google's vacation rentals (whole flats and houses) instead of hotels


@dataclass(frozen=True)
class SitePrice:
    """One booking site's offer for a property, from Google's property details."""
    source: str
    link: str
    nightly: float | None
    total: float | None
    official: bool = False


class GoogleProvider(Protocol):
    name: str

    async def flights(self, q: FlightQuery, departure_token: str = "") -> FlightResults: ...
    async def hotels(self, q: HotelQuery) -> list[Hotel]: ...
    async def hotel_prices(self, q: HotelQuery, token: str) -> list[SitePrice]: ...
    async def calendar(self, q: CalendarQuery) -> list[CalendarPrice]: ...
    async def credits_left(self) -> int | None: ...


def flight_params(q: FlightQuery, departure_token: str = "") -> dict:
    # SerpApi "stops": 0 any, 1 nonstop, 2 up to one stop, 3 up to two.
    stops = 0 if q.max_stops is None else min(q.max_stops + 1, 3)
    p = {
        "engine": "google_flights",
        "departure_id": q.origin,
        "arrival_id": ",".join(q.destinations),
        "outbound_date": q.depart.isoformat(),
        "type": "1" if q.return_date else "2",
        "currency": q.currency.upper(),
        "hl": "en",
        "gl": "ca",
        "adults": str(q.adults),
        "stops": str(stops),
        "layover_duration": f"{q.min_layover},{q.max_layover}",
        "bags": str(q.bags),
    }
    if q.return_date and q.return_from:
        # Open jaw is Google's multi-city search: out to the destination, back from another city.
        p["type"] = "3"
        p["multi_city_json"] = json.dumps([
            {"departure_id": q.origin, "arrival_id": ",".join(q.destinations), "date": q.depart.isoformat()},
            {"departure_id": q.return_from, "arrival_id": q.origin, "date": q.return_date.isoformat()},
        ])
        for k in ("departure_id", "arrival_id", "outbound_date"):
            p.pop(k)
    elif q.return_date:
        p["return_date"] = q.return_date.isoformat()
    if q.exclude_conns:
        p["exclude_conns"] = ",".join(q.exclude_conns)
    if departure_token:
        p["departure_token"] = departure_token
    return p


def _time(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


def parse_itinerary(d: dict, currency: str) -> Itinerary:
    segs = tuple(
        Segment(
            from_code=f["departure_airport"]["id"], to_code=f["arrival_airport"]["id"],
            from_name=f["departure_airport"].get("name", ""), to_name=f["arrival_airport"].get("name", ""),
            depart_at=_time(f["departure_airport"]["time"]), arrive_at=_time(f["arrival_airport"]["time"]),
            airline=f.get("airline", ""), flight_number=f.get("flight_number", ""), minutes=int(f.get("duration") or 0),
            airplane=f.get("airplane", ""), airline_logo=f.get("airline_logo", ""), overnight=bool(f.get("overnight")),
        )
        for f in d["flights"]
    )
    given = d.get("layovers") or []
    lays = []
    for i in range(len(segs) - 1):
        a, b = segs[i], segs[i + 1]
        g = given[i] if i < len(given) else {}
        # Both times are local to the layover airport, so the difference is the real wait.
        minutes = int(g.get("duration") or (b.depart_at - a.arrive_at).total_seconds() // 60)
        lays.append(Layover(airport=a.to_code, next_airport=b.from_code, minutes=minutes,
                            name=g.get("name") or a.to_name, overnight=bool(g.get("overnight")) or a.arrive_at.date() != b.depart_at.date()))
    price = d.get("price")
    return Itinerary(
        segments=segs, layovers=tuple(lays), price=float(price) if price is not None else None, currency=currency,
        total_minutes=int(d.get("total_duration") or 0), departure_token=d.get("departure_token", ""),
        extensions=tuple(d.get("extensions") or ()),
    )


def parse_flights(body: dict, currency: str) -> FlightResults:
    its = []
    for row in (body.get("best_flights") or []) + (body.get("other_flights") or []):
        try:
            its.append(parse_itinerary(row, currency))
        except (KeyError, ValueError, TypeError) as exc:
            log.debug("skipping malformed itinerary: %s", exc)
    insights = body.get("price_insights") or {}
    rng = insights.get("typical_price_range") or [None, None]
    return FlightResults(
        itineraries=its,
        google_url=(body.get("search_metadata") or {}).get("google_flights_url", ""),
        price_level=insights.get("price_level", ""),
        typical_low=rng[0], typical_high=rng[1] if len(rng) > 1 else None,
    )


def calendar_params(q: CalendarQuery) -> dict:
    p = {"engine": "google_flights_calendar", "departure_id": q.origin, "arrival_id": q.destination,
         "date_range_start": q.start.isoformat(), "date_range_end": q.end.isoformat(),
         "currency": q.currency.upper(), "hl": "en", "gl": "ca", "type": "1" if q.nights else "2"}
    if q.nights:
        p["round_trip_days"] = str(q.nights)
    return p


def parse_calendar(body: dict) -> list[CalendarPrice]:
    out = []
    for row in body.get("prices") or []:
        try:
            ret = row.get("return_date")
            out.append(CalendarPrice(outbound=date.fromisoformat(row["outbound_date"]),
                                     inbound=date.fromisoformat(ret) if ret else None,
                                     price=float(row["price"]), low=bool(row.get("low_price"))))
        except (KeyError, ValueError, TypeError):
            continue
    return out


def hotel_params(q: HotelQuery) -> dict:
    p = {"engine": "google_hotels", "q": q.near, "check_in_date": q.check_in.isoformat(),
         "check_out_date": q.check_out.isoformat(), "adults": str(q.adults), "currency": q.currency.upper(),
         "gl": "ca", "hl": "en"}
    if q.rentals:
        p["vacation_rentals"] = "true"
    return p


def parse_hotels(body: dict, currency: str) -> list[Hotel]:
    out = []
    for p in body.get("properties") or []:
        rate = p.get("rate_per_night") or {}
        gps = p.get("gps_coordinates") or {}
        images = p.get("images") or [{}]
        out.append(Hotel(
            name=p.get("name", "?"), price=rate.get("extracted_lowest"), currency=currency,
            rating=p.get("overall_rating"), reviews=int(p.get("reviews") or 0), stars=p.get("extracted_hotel_class"),
            lat=gps.get("latitude"), lon=gps.get("longitude"), link=p.get("link", ""),
            thumbnail=images[0].get("thumbnail", ""), amenities=tuple((p.get("amenities") or [])[:8]),
            total=(p.get("total_rate") or {}).get("extracted_lowest"),
            token=p.get("property_token", ""), kind=p.get("type", ""),
        ))
    return out


def parse_site_prices(body: dict, nights: int = 1) -> list[SitePrice]:
    """Cheapest offer per site, cheapest first; Google repeats featured sites in the full list."""
    def key(p: SitePrice) -> float:
        # Some sites give only a nightly rate; compare whole stays.
        return p.total if p.total is not None else p.nightly * nights if p.nightly is not None else 1e12

    best: dict[str, SitePrice] = {}
    for p in (body.get("featured_prices") or []) + (body.get("prices") or []):
        source = p.get("source")
        if not source:
            continue
        sp = SitePrice(source=source, link=p.get("link", ""), nightly=(p.get("rate_per_night") or {}).get("extracted_lowest"),
                       total=(p.get("total_rate") or {}).get("extracted_lowest"), official=bool(p.get("official")))
        old = best.get(source)
        if old is None or key(sp) < key(old):
            best[source] = sp
    return sorted(best.values(), key=key)


class SerpApiProvider:
    name = "serpapi"

    def __init__(self, api_key: str, client: httpx.AsyncClient, cache: ApiCache, spend=None,
                 flights_ttl: float = 6 * 3600, hotels_ttl: float = 12 * 3600):
        if not api_key:
            raise ValueError("SERPAPI_KEY is not set")
        self._key = api_key
        self._client = client
        self._cache = cache
        self._spend = spend or (lambda: None)  # quota hook, called only for real network calls
        self._ttl = {"google_flights": flights_ttl, "google_flights_calendar": flights_ttl, "google_hotels": hotels_ttl}

    async def _get(self, params: dict) -> dict:
        ttl = self._ttl.get(params.get("engine", ""), self._ttl["google_flights"])
        return await self._cache.get_or_fetch(
            cache_key("serpapi", params), ttl, lambda: self._fetch(params),
            ttl_for=lambda body: ttl if body else min(ttl, EMPTY_RESULT_TTL))

    async def _fetch(self, params: dict) -> dict:
        self._spend()
        try:
            # SerpApi only takes the key as a query parameter, so never log or echo the URL.
            resp = await self._client.get(API_URL, params={**params, "api_key": self._key}, timeout=60)
        except httpx.HTTPError as exc:
            raise SourceError(tr("SerpApi недоступен: {name}", name=exc.__class__.__name__)) from None
        body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        if resp.status_code == 401:
            raise SourceError(tr("SerpApi отклонил ключ (401). Проверь SERPAPI_KEY."))
        if resp.status_code == 429:
            raise SourceError(tr("SerpApi: закончились поиски на этот месяц или слишком часто (429)."))
        if resp.status_code >= 400 or body.get("error"):
            err = body.get("error") or f"HTTP {resp.status_code}"
            if "hasn't returned any results" in err:
                return {}
            raise SourceError(f"SerpApi: {err}")
        return body

    async def flights(self, q: FlightQuery, departure_token: str = "") -> FlightResults:
        return parse_flights(await self._get(flight_params(q, departure_token)), q.currency)

    async def hotels(self, q: HotelQuery) -> list[Hotel]:
        params = {**hotel_params(q), "sort_by": "3"}
        if q.stars:
            params["hotel_class"] = ",".join(str(c) for c in q.stars)
        body = await self._get(params)
        return parse_hotels(body, q.currency)

    async def hotel_prices(self, q: HotelQuery, token: str) -> list[SitePrice]:
        return parse_site_prices(await self._get({**hotel_params(q), "property_token": token}),
                                 max(1, (q.check_out - q.check_in).days))

    async def calendar(self, q: CalendarQuery) -> list[CalendarPrice]:
        return parse_calendar(await self._get(calendar_params(q)))

    async def credits_left(self) -> int | None:
        try:
            resp = await self._client.get(ACCOUNT_URL, params={"api_key": self._key}, timeout=15)
            return int(resp.json().get("total_searches_left")) if resp.status_code == 200 else None
        except (httpx.HTTPError, ValueError, TypeError):
            return None


class NoGoogle:
    name = "none"

    async def flights(self, q: FlightQuery, departure_token: str = "") -> FlightResults:
        raise SourceError(tr("Не задан SERPAPI_KEY: проверка рейсов через Google Flights недоступна."))

    async def hotels(self, q: HotelQuery) -> list[Hotel]:
        raise SourceError(tr("Не задан SERPAPI_KEY: поиск отелей недоступен."))

    async def hotel_prices(self, q: HotelQuery, token: str) -> list[SitePrice]:
        raise SourceError(tr("Не задан SERPAPI_KEY: поиск отелей недоступен."))

    async def calendar(self, q: CalendarQuery) -> list[CalendarPrice]:
        raise SourceError(tr("Не задан SERPAPI_KEY: проверка рейсов через Google Flights недоступна."))

    async def credits_left(self) -> int | None:
        return None
