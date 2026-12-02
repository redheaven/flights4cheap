"""Ground legs (train, bus, tram) from Transitous, the free community public-transport router for Europe (MOTIS)."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Protocol

import httpx

from app.cache import ApiCache, cache_key
from app.sources import SourceError

API = "https://api.transitous.org/api/v1"
# Everything but planes: flights are what the rest of the app is for.
GROUND_MODES = ("TRAM,SUBWAY,FERRY,BUS,COACH,RAIL,HIGHSPEED_RAIL,LONG_DISTANCE,NIGHT_RAIL,"
                "REGIONAL_FAST_RAIL,REGIONAL_RAIL,METRO,FUNICULAR,CABLE_CAR")
USER_AGENT = "F4C personal travel planner (self-hosted)"
TTL = 24 * 3600  # timetables change rarely
MAX_WAIT = timedelta(hours=12)  # a longer wait for the first bus or train means the timetable is missing


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float
    detail: str = ""


@dataclass(frozen=True)
class GroundLeg:
    mode: str
    name: str
    from_name: str
    to_name: str
    depart: datetime  # UTC
    arrive: datetime


@dataclass(frozen=True)
class GroundRoute:
    minutes: int
    transfers: int
    depart: datetime  # UTC
    arrive: datetime
    legs: tuple[GroundLeg, ...]
    estimated: bool = False  # True when no timetable was found and the time is a distance guess
    typical: bool = False  # timetable for the date isn't published yet; taken from the same weekday soon


def shift(r: GroundRoute, delta: timedelta) -> GroundRoute:
    return replace(r, depart=r.depart + delta, arrive=r.arrive + delta,
                   legs=tuple(replace(l, depart=l.depart + delta, arrive=l.arrive + delta) for l in r.legs))


class TransitRouter(Protocol):
    async def route(self, a: tuple[float, float], b: tuple[float, float], depart: datetime) -> GroundRoute | None: ...
    async def geocode(self, text: str) -> list[Place]: ...


def _utc(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def parse_plan(body: dict) -> GroundRoute | None:
    """Pick the itinerary that gets there first; fewer transfers break ties."""
    best = None
    for it in body.get("itineraries") or []:
        try:
            legs = tuple(
                GroundLeg(mode=l.get("mode", ""), name=(l.get("routeShortName") or l.get("headsign") or "").strip(),
                          from_name=(l.get("from") or {}).get("name", ""), to_name=(l.get("to") or {}).get("name", ""),
                          depart=_utc(l["startTime"]), arrive=_utc(l["endTime"]))
                for l in it.get("legs", []) if l.get("mode") not in ("WALK", "BIKE", "CAR")
            )
            r = GroundRoute(minutes=int(it["duration"]) // 60, transfers=int(it.get("transfers", 0)),
                            depart=_utc(it["startTime"]), arrive=_utc(it["endTime"]), legs=legs)
        except (KeyError, ValueError, TypeError):
            continue
        if best is None or (r.arrive, r.transfers) < (best.arrive, best.transfers):
            best = r
    return best


def estimate(a: tuple[float, float], b: tuple[float, float], depart: datetime) -> GroundRoute:
    from app.geo import km_between
    km = km_between(a[0], a[1], b[0], b[1]) * 1.25
    minutes = int(30 + km / 70 * 60)
    return GroundRoute(minutes=minutes, transfers=1 if km > 40 else 0, depart=depart,
                       arrive=depart + timedelta(minutes=minutes), legs=(), estimated=True)


class TransitousRouter:
    def __init__(self, client: httpx.AsyncClient, cache: ApiCache, now=None):
        self._client = client
        self._cache = cache
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._sem = asyncio.Semaphore(2)  # a free community service: don't hammer it

    async def _get(self, path: str, params: dict) -> dict | list:
        async with self._sem:
            for attempt in (1, 2):
                try:
                    resp = await self._client.get(f"{API}/{path}", params=params, headers={"User-Agent": USER_AGENT}, timeout=40)
                except httpx.HTTPError as exc:
                    if attempt == 2:
                        raise SourceError(f"Transitous: {exc.__class__.__name__}") from None
                    continue
                if resp.status_code == 200:
                    return resp.json()
                if attempt == 2 or resp.status_code not in (429, 500, 502, 503, 504):
                    raise SourceError(f"Transitous: HTTP {resp.status_code}")
                await asyncio.sleep(1.5)
        raise SourceError("Transitous: no response")

    async def route(self, a: tuple[float, float], b: tuple[float, float], depart: datetime) -> GroundRoute | None:
        r = await self._route(a, b, depart)
        if r and r.depart - depart <= MAX_WAIT:
            return r
        # Far-off dates often have no (or a partial) timetable yet, e.g. Polish rail before the yearly
        # change, which shows up as nothing found or a first departure days later. Timetables repeat
        # weekly, so ask for the same weekday and time in the coming week.
        weeks = (depart - self._now()).days // 7
        if weeks >= 1:
            delta = timedelta(weeks=weeks)
            typical = await self._route(a, b, depart - delta)
            if typical and (r is None or typical.arrive + delta < r.arrive):
                return replace(shift(typical, delta), typical=True)
        return r

    async def _route(self, a: tuple[float, float], b: tuple[float, float], depart: datetime) -> GroundRoute | None:
        # Round to 30 minutes so nearby flight arrivals share cached answers.
        slot = depart.astimezone(timezone.utc).replace(second=0, microsecond=0)
        slot -= timedelta(minutes=slot.minute % 30)
        params = {"fromPlace": f"{a[0]:.4f},{a[1]:.4f}", "toPlace": f"{b[0]:.4f},{b[1]:.4f}",
                  "time": slot.strftime("%Y-%m-%dT%H:%M:%SZ"), "numItineraries": 3, "transitModes": GROUND_MODES,
                  # Airports are often a long walk or a shuttle away from the first stop.
                  "maxPreTransitTime": 2700, "maxPostTransitTime": 1800}
        body = await self._cache.get_or_fetch(cache_key("transitous", params), TTL, lambda: self._get("plan", params))
        return parse_plan(body if isinstance(body, dict) else {})

    async def geocode(self, text: str) -> list[Place]:
        params = {"text": text.strip()}
        rows = await self._cache.get_or_fetch(cache_key("transitous", {"geocode": params}), 7 * 86400,
                                              lambda: self._wrap(self._get("geocode", params)))
        out = []
        for r in rows.get("items", []):
            if r.get("lat") is None or r.get("type") not in ("PLACE", "ADDRESS"):
                continue
            areas = [a.get("name") for a in (r.get("areas") or []) if a.get("name") and a.get("name") != r.get("name")]
            out.append(Place(name=r.get("name", "?"), lat=r["lat"], lon=r["lon"], detail=", ".join(dict.fromkeys(areas[-2:]))))
        return out[:8]

    @staticmethod
    async def _wrap(coro) -> dict:
        return {"items": await coro}


class EstimateRouter:
    """Demo and fallback: distance-based guesses, no network."""

    async def route(self, a: tuple[float, float], b: tuple[float, float], depart: datetime) -> GroundRoute | None:
        r = estimate(a, b, depart + timedelta(minutes=20))
        mode = "COACH" if r.minutes > 90 else "BUS"
        leg = GroundLeg(mode=mode, name="", from_name="", to_name="", depart=r.depart, arrive=r.arrive)
        return GroundRoute(r.minutes + 20, r.transfers, depart, r.arrive, (leg,), estimated=False)

    async def geocode(self, text: str) -> list[Place]:
        return []

