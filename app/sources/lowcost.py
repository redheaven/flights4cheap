"""Low-cost airlines that the Travelpayouts cache barely sees: Ryanair and Wizz Air.

Both answer the same public JSON endpoints their own fare calendars use. No keys; answers are cached, and Wizz
requests go one or two at a time, so the load stays at what one person clicking through their site would make."""
from __future__ import annotations

import asyncio
import calendar
import dataclasses
import logging
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.cache import ApiCache, cache_key
from app.geo import km_between
from app.models import Leg, Offer
from app.places import Places
from app.sources import SourceError, SourceQuery
from app.sources.fx import Rates

log = logging.getLogger(__name__)

USER_AGENT = "F4C personal travel planner (self-hosted)"
FARES_TTL = 6 * 3600
NETWORK_TTL = 24 * 3600


def month_window(month: str, today: date, date_from: date | None = None, date_to: date | None = None) -> tuple[date, date] | None:
    """Days of a YYYY-MM month that are bookable and inside the search window; None when there are none."""
    y, m = map(int, month.split("-"))
    start, end = date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    start = max(start, today, date_from or start)
    end = min(end, date_to or end)
    return (start, end) if start <= end else None


def months_of(start: date, end: date) -> list[date]:
    """First days of the months between two dates."""
    out, cur = [], start.replace(day=1)
    while cur <= end:
        out.append(cur)
        cur = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
    return out


def _dt(s: str, places: Places | None = None, airport: str = "") -> datetime:
    """Airline times are local to the airport; attach its zone so they compare with other sources' times."""
    t = datetime.fromisoformat(s[:19])
    a = places.airport(airport) if places and airport else None
    try:
        return t.replace(tzinfo=ZoneInfo(a.tz)) if a and a.tz else t
    except (ZoneInfoNotFoundError, ValueError):
        return t


def flight_minutes(places: Places, a: str, b: str) -> int:
    """Rough block time from the distance, for airlines that publish departures only."""
    pa, pb = places.airport(a), places.airport(b)
    if not (pa and pb):
        return 180
    return round(km_between(pa.lat, pa.lon, pb.lat, pb.lon) / 750 * 60) + 35


def cap_range(r: tuple[date, date], days: int = 30) -> tuple[date, date]:
    return r[0], min(r[1], r[0] + timedelta(days=days))


def _city(places: Places, airport: str) -> str:
    c = places.city(airport)
    return c.code if c else airport


# --- Ryanair -------------------------------------------------------------------------------------
RYANAIR_FARES = "https://services-api.ryanair.com/farfnd/v4"
RYANAIR_AIRPORTS = "https://www.ryanair.com/api/views/locate/5/airports/en/active"
# Ryanair prices only in the currencies of its markets; for others (CAD, USD) it answers with every price empty.
RYANAIR_CURRENCIES = {"eur", "gbp", "pln", "nok", "sek", "dkk", "czk", "huf", "chf", "ron", "bgn", "mad"}


def ryanair_currency(currency: str) -> str:
    """The currency to ask Ryanair for; anything it doesn't sell in is asked in EUR and converted."""
    return currency.upper() if currency.lower() in RYANAIR_CURRENCIES else "EUR"


def ryanair_link(origin: str, dest: str, out: date, back: date | None) -> str:
    q = f"adults=1&teens=0&children=0&infants=0&dateOut={out.isoformat()}&originIata={origin}&destinationIata={dest}"
    q += f"&isReturn=true&dateIn={back.isoformat()}" if back else "&isReturn=false"
    return f"https://www.ryanair.com/gb/en/trip/flights/select?{q}"


def parse_ryanair_days(body: dict, start: date, end: date) -> list[tuple[str, str | None, float, str]]:
    """cheapestPerDay answer -> (departure, arrival, price, currency) for days in [start, end] that can be booked."""
    out = []
    for f in (body.get("outbound") or {}).get("fares") or []:
        try:
            day = date.fromisoformat(f["day"])
            if f.get("unavailable") or f.get("soldOut") or not f.get("price") or not (start <= day <= end):
                continue
            out.append((f["departureDate"], f.get("arrivalDate"), float(f["price"]["value"]), f["price"]["currencyCode"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def parse_ryanair(body: dict, places: Places, rate: float, currency: str) -> list[Offer]:
    """Fare finder answer -> offers: one (the cheapest) per destination."""
    out = []
    for f in body.get("fares") or []:
        try:
            ob, ib = f["outbound"], f.get("inbound")
            price = (f.get("summary") or {}).get("price", {}).get("value") if ib else ob["price"]["value"]
            dep, arr = ob["departureAirport"]["iataCode"], ob["arrivalAirport"]["iataCode"]
            depart = _dt(ob["departureDate"], places, dep)
            back = _dt(ib["departureDate"], places, arr) if ib else None
        except (KeyError, TypeError, ValueError):
            continue
        if not price:
            continue
        out.append(Offer(
            origin=_city(places, dep), destination=_city(places, arr), depart_at=depart, return_at=back,
            price=round(price * rate), currency=currency, airline="FR", flight_number=ob.get("flightNumber", ""),
            origin_airport=dep, destination_airport=arr, link=ryanair_link(dep, arr, depart.date(), back.date() if back else None),
            source="ryanair",
        ))
    return out


class RyanairSource:
    name = "ryanair"

    def __init__(self, client: httpx.AsyncClient, cache: ApiCache, places: Places, fx: Rates, today=date.today):
        self._client, self._cache, self._places, self._fx, self._today = client, cache, places, fx, today

    async def _get(self, url: str, params: dict | None = None) -> dict | list:
        try:
            resp = await self._client.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SourceError(f"Ryanair: {exc.__class__.__name__}") from None

    async def airports(self) -> set[str]:
        body = await self._cache.get_or_fetch(cache_key("ryanair", {"airports": 1}), NETWORK_TTL * 7,
                                              lambda: self._wrap(self._get(RYANAIR_AIRPORTS)))
        return {a.get("code") for a in body.get("items", []) if a.get("code")}

    @staticmethod
    async def _wrap(coro) -> dict:
        return {"items": await coro}

    async def _rate(self, src: str, dst: str) -> float:
        return 1.0 if src.lower() == dst.lower() else await self._fx.rate(src, dst)

    async def _days(self, a: str, b: str, start: date, end: date, currency: str) -> list[tuple[datetime, float, datetime | None]]:
        """Cheapest fare per day from a to b between two dates, in the wanted currency, with the arrival time."""
        out = []
        for month in months_of(start, end):
            params = {"outboundMonthOfDate": month.isoformat(), "currency": ryanair_currency(currency), "market": "en-gb"}
            url = f"{RYANAIR_FARES}/oneWayFares/{a}/{b}/cheapestPerDay"
            try:
                body = await self._cache.get_or_fetch(cache_key("ryanair", {"days": f"{a}-{b}", **params}), FARES_TTL,
                                                      lambda: self._get(url, params))
            except SourceError:
                continue  # no such route that month
            for when, arrive, price, cur in parse_ryanair_days(body, start, end):
                out.append((_dt(when, self._places, a), price * await self._rate(cur, currency),
                            _dt(arrive, self._places, b) if arrive else None))
        return out

    # Self-transfer legs (see selftransfer.py)
    airline = "FR"

    async def neighbours(self, airports: list[str], start: date, end: date, currency: str) -> dict[str, set[str]]:
        """Where Ryanair flies from these airports in the dates (one cached request per airport)."""
        served = await self.airports()
        out = {}
        for a in airports:
            if a not in served:
                continue
            q = SourceQuery(origin=a, destination=None, month=start.strftime("%Y-%m"), one_way=True,
                            direct_only=True, currency=currency)
            try:
                out[a] = {o.destination_airport for o in await self._anywhere(a, q, start, end)}
            except SourceError:
                continue
        return out

    async def flights(self, a: str, b: str, out: tuple[date, date], back: tuple[date, date] | None,
                      currency: str) -> tuple[list[Leg], list[Leg]]:
        """Day-by-day fares a -> b in `out`, and b -> a in `back`."""
        def legs(x, y, days):
            return [Leg(x, y, d, arr or d + timedelta(minutes=flight_minutes(self._places, x, y)), "FR", round(p),
                        ryanair_link(x, y, d.date(), None)) for d, p, arr in days]
        there = legs(a, b, await self._days(a, b, *out, currency))
        back_legs = legs(b, a, await self._days(b, a, *back, currency)) if back else []
        return there, back_legs

    async def _pair_by_day(self, a: str, b: str, q: SourceQuery, start: date, end: date) -> list[Offer]:
        outs = await self._days(a, b, start, end, q.currency)
        make = lambda d, r, price: Offer(  # noqa: E731
            origin=_city(self._places, a), destination=_city(self._places, b), depart_at=d, return_at=r,
            price=round(price), currency=q.currency, airline="FR", origin_airport=a, destination_airport=b,
            link=ryanair_link(a, b, d.date(), r.date() if r else None), source="ryanair")
        if q.one_way or not outs:
            return [make(d, None, p) for d, p, _ in outs] if q.one_way else []
        backs = await self._days(b, a, start + timedelta(days=q.min_nights), end + timedelta(days=q.max_nights), q.currency)
        return [make(o[0], r[0], total) for o, r, total in combine_round_trips(outs, backs, q.min_nights, q.max_nights)]

    async def _anywhere(self, airport: str, q: SourceQuery, start: date, end: date) -> list[Offer]:
        """One request: the cheapest fare to every destination from this airport within the dates."""
        params = {"departureAirportIataCode": airport, "outboundDepartureDateFrom": start.isoformat(),
                  "outboundDepartureDateTo": end.isoformat(), "currency": ryanair_currency(q.currency), "market": "en-gb"}
        if q.one_way:
            url = f"{RYANAIR_FARES}/oneWayFares"
        else:
            url = f"{RYANAIR_FARES}/roundTripFares"
            params |= {"inboundDepartureDateFrom": (start + timedelta(days=q.min_nights)).isoformat(),
                       "inboundDepartureDateTo": (end + timedelta(days=q.max_nights)).isoformat(),
                       "durationFrom": max(1, q.min_nights), "durationTo": max(1, q.max_nights)}
        body = await self._cache.get_or_fetch(cache_key("ryanair", params), FARES_TTL, lambda: self._get(url, params))
        fares = body.get("fares") or []
        # Fares come in the asked currency; convert only if Ryanair answered in another one.
        got = ((fares[0].get("summary") or fares[0]["outbound"]).get("price") or {}).get("currencyCode", q.currency) if fares else q.currency
        return parse_ryanair(body, self._places, await self._rate(got, q.currency), q.currency)

    async def fetch(self, q: SourceQuery) -> list[Offer]:
        window = month_window(q.month, self._today(), q.date_from, q.date_to)
        if not window:
            return []
        served = await self.airports()
        origins = [a for a in self._places.airports_of(q.origin) if a in served]
        if not origins:
            return []
        start, end = window
        if not q.destination:
            results = await asyncio.gather(*(self._anywhere(a, q, start, end) for a in origins))
            return [o for r in results for o in r]
        # A known destination: every day's price, so weekday and nights filters have something to pick from.
        # The "anywhere" answer (one cached request per airport) says which pairs Ryanair flies in these dates.
        want = set(self._places.airports_of(q.destination)) & served
        one_way = dataclasses.replace(q, one_way=True)
        flown = await asyncio.gather(*(self._anywhere(a, one_way, start, end) for a in origins))
        pairs = {(o.origin_airport, o.destination_airport) for r in flown for o in r if o.destination_airport in want}
        results = await asyncio.gather(*(self._pair_by_day(a, b, q, start, end) for a, b in sorted(pairs)))
        return [o for r in results for o in r]


# --- Wizz Air ------------------------------------------------------------------------------------
WIZZ_API = "https://be.wizzair.com/{version}/Api"
WIZZ_KNOWN_VERSION = "29.27.0"  # the API path carries the site's build number; newer ones are found by probing
MAX_WIZZ_PAIRS = 6  # "anywhere" from a big Wizz base would otherwise mean dozens of calls
WIZZ_GAP = 1.0  # seconds between requests: their API answers 503 to bursts
WIZZ_COOLDOWN = 30 * 60  # after a 503/429, leave Wizz alone for this long


def next_versions(version: str) -> list[str]:
    """Builds that could have replaced this one, nearest first."""
    major, minor, patch = (int(x) for x in version.split("."))
    out = [f"{major}.{minor}.{patch + i}" for i in (1, 2, 3)]
    out += [f"{major}.{minor + i}.{p}" for i in (1, 2, 3, 4) for p in (0, 1)]
    out += [f"{major + 1}.{m}.0" for m in (0, 1, 2)]
    return out


def wizz_link(origin: str, dest: str, out: date, back: date | None) -> str:
    return (f"https://wizzair.com/en-gb/booking/select-flight/{origin}/{dest}/{out.isoformat()}/"
            f"{back.isoformat() if back else 'null'}/1/0/0/null")


def parse_wizz_flights(flights: list[dict]) -> list[tuple[datetime, float, str]]:
    """(departure, price, currency) for flights with a real price; "checkPrice" days have none."""
    out = []
    for f in flights or []:
        try:
            price = f["price"]["amount"]
            if f.get("priceType") != "price" or not price:
                continue
            out.append((_dt(f["departureDates"][0]), float(price), f["price"]["currencyCode"]))
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return out


def combine_round_trips(outs, backs, min_n: int, max_n: int) -> list[tuple[tuple, tuple, float]]:
    """Cheapest way back for each way out within the nights range; prices already in one currency."""
    res = []
    for o in outs:
        fits = [b for b in backs if min_n <= (b[0].date() - o[0].date()).days <= max_n]
        if fits:
            b = min(fits, key=lambda x: x[1])
            res.append((o, b, o[1] + b[1]))
    return res


class WizzSource:
    name = "wizzair"

    def __init__(self, client: httpx.AsyncClient, cache: ApiCache, places: Places, fx: Rates, today=date.today):
        self._client, self._cache, self._places, self._fx, self._today = client, cache, places, fx, today
        self._version = WIZZ_KNOWN_VERSION
        self._sem = asyncio.Semaphore(1)
        self._last = 0.0
        self._cool_until = 0.0

    async def _call(self, method: str, path: str, **kw) -> httpx.Response:
        loop = asyncio.get_running_loop()
        async with self._sem:
            if loop.time() < self._cool_until:
                raise SourceError("Wizz Air: pausing after being rate limited")
            wait = self._last + WIZZ_GAP - loop.time()
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                resp = await self._client.request(method, WIZZ_API.format(version=self._version) + path,
                                                  headers={"User-Agent": USER_AGENT}, timeout=30, **kw)
            finally:
                self._last = loop.time()
            if resp.status_code in (429, 503):
                self._cool_until = loop.time() + WIZZ_COOLDOWN
                log.warning("Wizz Air answered %s; pausing it for %d min", resp.status_code, WIZZ_COOLDOWN // 60)
            return resp

    async def _api(self, method: str, path: str, **kw) -> dict:
        try:
            resp = await self._call(method, path, **kw)
            if resp.status_code == 404:  # the build moved on: find the new one, then retry once
                await self._discover()
                resp = await self._call(method, path, **kw)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            raise SourceError(f"Wizz Air: HTTP {exc.response.status_code}") from None
        except (httpx.HTTPError, ValueError) as exc:
            raise SourceError(f"Wizz Air: {exc.__class__.__name__}") from None

    async def _discover(self) -> None:
        old = self._version
        body = await self._cache.get_or_fetch(cache_key("wizz", {"after": old}), 30 * 86400, lambda: self._probe(old))
        if body.get("version"):
            self._version = body["version"]
            log.info("Wizz Air API moved from %s to %s", old, self._version)

    async def _probe(self, old: str) -> dict:
        loop = asyncio.get_running_loop()
        for v in next_versions(old):
            await asyncio.sleep(WIZZ_GAP)
            try:
                r = await self._client.get(WIZZ_API.format(version=v) + "/asset/map", params={"languageCode": "en-gb"},
                                           headers={"User-Agent": USER_AGENT}, timeout=30)
            except httpx.HTTPError:
                continue
            if r.status_code == 200:
                return {"version": v}
            if r.status_code in (429, 503):  # told to slow down: stop probing, try again later
                self._cool_until = loop.time() + WIZZ_COOLDOWN
                break
        raise SourceError("Wizz Air: API version not found")

    async def routes(self) -> dict[str, list[str]]:
        body = await self._cache.get_or_fetch(cache_key("wizz", {"map": 1}), NETWORK_TTL,
                                              lambda: self._api("GET", "/asset/map", params={"languageCode": "en-gb"}))
        return {c["iata"]: [k["iata"] for k in c.get("connections", [])] for c in body.get("cities", []) if c.get("iata")}

    async def _timetable(self, legs: list[tuple[str, str, date, date]]) -> dict:
        payload = {"flightList": [{"departureStation": a, "arrivalStation": b, "from": f.isoformat(), "to": t.isoformat()}
                                  for a, b, f, t in legs],
                   "priceType": "regular", "adultCount": 1, "childCount": 0, "infantCount": 0}
        return await self._cache.get_or_fetch(cache_key("wizz", payload), FARES_TTL,
                                              lambda: self._api("POST", "/search/timetable", json=payload))

    async def _convert(self, items, currency: str):
        out = []
        for when, price, cur in items:
            rate = 1.0 if cur.lower() == currency.lower() else await self._fx.rate(cur, currency)
            out.append((when, price * rate))
        return out

    async def _pair(self, a: str, b: str, q: SourceQuery, start: date, end: date) -> list[Offer]:
        # One timetable request covers at most a month per direction.
        legs = [(a, b, start, end)]
        if not q.one_way:
            back_from = start + timedelta(days=max(1, q.min_nights))
            legs.append((b, a, back_from, min(end + timedelta(days=q.max_nights), back_from + timedelta(days=30))))
        try:
            body = await self._timetable(legs)
        except SourceError as exc:
            log.info("%s %s-%s skipped", exc, a, b)
            return []
        outs = await self._convert(parse_wizz_flights(body.get("outboundFlights")), q.currency)
        local = lambda t, airport: _dt(t.isoformat(), self._places, airport)  # noqa: E731
        make = lambda d, r, price: Offer(  # noqa: E731
            origin=_city(self._places, a), destination=_city(self._places, b), depart_at=local(d, a),
            return_at=local(r, b) if r else None,
            price=round(price), currency=q.currency, airline="W6", origin_airport=a, destination_airport=b,
            link=wizz_link(a, b, d.date(), r.date() if r else None), source="wizzair")
        if q.one_way:
            return [make(d, None, p) for d, p in outs]
        backs = await self._convert(parse_wizz_flights(body.get("returnFlights")), q.currency)
        return [make(o[0], r[0], total) for o, r, total in combine_round_trips(outs, backs, q.min_nights, q.max_nights)]

    # Self-transfer legs (see selftransfer.py)
    airline = "W6"

    async def neighbours(self, airports: list[str], start: date, end: date, currency: str) -> dict[str, set[str]]:
        net = await self.routes()
        return {a: set(net[a]) for a in airports if net.get(a)}

    async def flights(self, a: str, b: str, out: tuple[date, date], back: tuple[date, date] | None,
                      currency: str) -> tuple[list[Leg], list[Leg]]:
        """Both directions in one timetable request; empty when Wizz is unavailable."""
        legs = [(a, b, *cap_range(out))] + ([(b, a, *cap_range(back))] if back else [])
        try:
            body = await self._timetable(legs)
        except SourceError as exc:
            log.info("%s %s-%s skipped", exc, a, b)
            return [], []

        async def make(x, y, flights):
            out = []
            for when, price in await self._convert(parse_wizz_flights(flights), currency):
                d = _dt(when.isoformat(), self._places, x)
                out.append(Leg(x, y, d, d + timedelta(minutes=flight_minutes(self._places, x, y)), "W6", round(price),
                               wizz_link(x, y, d.date(), None)))
            return out
        return await make(a, b, body.get("outboundFlights")), await make(b, a, body.get("returnFlights"))

    async def fetch(self, q: SourceQuery) -> list[Offer]:
        window = month_window(q.month, self._today(), q.date_from, q.date_to)
        if not window:
            return []
        net = await self.routes()
        pairs = []
        want = set(self._places.airports_of(q.destination)) | {q.destination} if q.destination else None
        for a in self._places.airports_of(q.origin):
            for b in net.get(a, []):
                if want is None or b in want:
                    pairs.append((a, b))
        if want is None and len(pairs) > MAX_WIZZ_PAIRS:
            pairs = sorted(pairs, key=lambda p: -self._places.importance(p[1]))[:MAX_WIZZ_PAIRS]
        out = []
        for a, b in pairs:  # one at a time; _call spaces them out anyway
            out += await self._pair(a, b, q, *window)
        return out
