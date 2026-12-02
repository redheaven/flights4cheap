"""City / country / airline names, from the public Travelpayouts directory (no token needed)."""
from __future__ import annotations

import json
import logging
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx

log = logging.getLogger(__name__)

DIRECTORY_URL = "https://api.travelpayouts.com/data/en/{name}.json"
LOCAL_URL = "https://api.travelpayouts.com/data/{lang}/{name}.json"
LANGS = ("ru", "uk")  # names in the other UI languages, for search and display
# The directory files Crimea (Simferopol, Sevastopol, Kerch) under a made-up "KX"; Crimea is Ukraine.
COUNTRY_FIXES = {"KX": "UA"}


def fold(text: str) -> str:
    """Lowercase without accents or hyphens, so "zielona gora" finds "Zielona Góra" and "зелена гура" finds "Зелёна-Гура"."""
    s = unicodedata.normalize("NFKD", (text or "").casefold().replace("ё", "е"))
    return " ".join("".join(ch for ch in s if not unicodedata.combining(ch)).replace("-", " ").split())
REFRESH_SECONDS = 7 * 24 * 3600


@dataclass(frozen=True)
class City:
    code: str
    name: str
    country_code: str
    country: str
    has_airport: bool = True
    lat: float | None = None
    lon: float | None = None
    tz: str = ""


@dataclass(frozen=True)
class Airport:
    code: str
    name: str
    city_code: str
    country_code: str
    lat: float
    lon: float
    tz: str = ""


class Places(Protocol):
    def city(self, code: str) -> City | None: ...
    def country_of(self, code: str) -> str: ...
    def airline(self, code: str) -> str: ...
    def search(self, query: str, limit: int = 10, airports_only: bool = True) -> list[City]: ...
    def city_name(self, code: str, lang: str) -> str: ...
    def country_name(self, code: str, lang: str) -> str: ...
    def countries(self) -> list[tuple[str, str]]: ...
    def countries_in(self, lang: str) -> list[tuple[str, str, str]]: ...
    def airport(self, code: str) -> Airport | None: ...
    def airports(self) -> list[Airport]: ...
    def airports_of(self, code: str) -> list[str]: ...
    def importance(self, code: str) -> float: ...
    def main_airport(self, code: str) -> str: ...
    def importance(self, code: str) -> float:
        """Rough size of an airport: number of routes (its own, or half of its city's)."""
        a = self._airports.get((code or "").upper())
        own = self._routes.get((code or "").upper(), 0)
        return max(own, self._city_routes.get(a.city_code, 0) / 2 if a else 0)

    def main_airport(self, code: str) -> str:
        """The busiest airport of a city (MIA for Miami, not the business-jet field next door)."""
        return max(self.airports_of(code), key=self.importance)

    def search_airports(self, query: str, limit: int = 8) -> list[Airport]: ...


class Directory:
    """In-memory lookup tables; loaded from a local cache, refreshed weekly."""

    def __init__(self, cities: list[dict], countries: list[dict], airlines: list[dict], airports: list[dict],
                 route_counts: dict[str, int] | None = None, names: dict[str, dict[str, dict[str, str]]] | None = None):
        # names: {"ru": {"cities": {code: name}, "countries": {code: name}}, ...}
        self._names = names or {}
        self._countries = {c["code"]: c.get("name") or c["code"] for c in countries
                           if c.get("code") and c["code"] not in COUNTRY_FIXES}
        self._cities: dict[str, City] = {}
        for c in cities:
            code = c.get("code")
            if not code:
                continue
            cc = c.get("country_code") or ""
            cc = COUNTRY_FIXES.get(cc, cc)
            coords = c.get("coordinates") or {}
            self._cities[code] = City(
                code=code,
                name=c.get("name") or code,
                country_code=cc,
                country=self._countries.get(cc, cc),
                has_airport=bool(c.get("has_flightable_airport", True)),
                lat=coords.get("lat"),
                lon=coords.get("lon"),
                tz=c.get("time_zone") or "",
            )
        # Prices can come back keyed by airport; map those to their city.
        self._airport_city = {a["code"]: a.get("city_code") for a in airports if a.get("code")}
        self._airports: dict[str, Airport] = {}
        for a in airports:
            coords = a.get("coordinates") or {}
            if a.get("code") and a.get("iata_type", "airport") == "airport" and a.get("flightable", True) \
                    and coords.get("lat") is not None:
                self._airports[a["code"]] = Airport(
                    code=a["code"], name=a.get("name") or a["code"], city_code=a.get("city_code") or a["code"],
                    country_code=COUNTRY_FIXES.get(a.get("country_code") or "", a.get("country_code") or ""),
                    lat=coords["lat"], lon=coords["lon"],
                    tz=a.get("time_zone") or "",
                )
        self._routes = route_counts or {}
        # The routes directory is dated (e.g. BER is listed under TXL/SXF), so a city's routes count too.
        self._city_routes: dict[str, int] = {}
        for code, n in self._routes.items():
            a = self._airports.get(code)
            if a:
                self._city_routes[a.city_code] = self._city_routes.get(a.city_code, 0) + n
        self._airlines = {a["code"]: a.get("name") or a["code"] for a in airlines if a.get("code")}
        self._folded = {code: {fold(c.name)} | {fold(t["cities"][code]) for t in self._names.values()
                                                 if code in t.get("cities", {})} for code, c in self._cities.items()}

    def city_name(self, code: str, lang: str) -> str:
        c = self.city(code)
        if not c:
            return code
        return (self._names.get(lang) or {}).get("cities", {}).get(c.code) or c.name

    def country_name(self, code: str, lang: str) -> str:
        return (self._names.get(lang) or {}).get("countries", {}).get(code) or self._countries.get(code, code)

    def countries_in(self, lang: str) -> list[tuple[str, str, str]]:
        """(code, local name, English name), sorted by the local name."""
        return sorted(((c, self.country_name(c, lang), n) for c, n in self._countries.items()), key=lambda r: r[1])

    def city(self, code: str) -> City | None:
        code = (code or "").upper()
        return self._cities.get(code) or self._cities.get(self._airport_city.get(code) or "")

    def country_of(self, code: str) -> str:
        c = self.city(code)
        if c:
            return c.country_code
        a = self._airports.get((code or "").upper())
        return a.country_code if a else ""

    def airport(self, code: str) -> Airport | None:
        return self._airports.get((code or "").upper())

    def airports(self) -> list[Airport]:
        return list(self._airports.values())

    def airports_of(self, code: str) -> list[str]:
        """An airport code stays itself; a city code expands to all of its airports."""
        code = (code or "").upper()
        if code in self._airports and self._airports[code].city_code != code:
            return [code]
        own = sorted(a.code for a in self._airports.values() if a.city_code == code)
        return own or [code]

    def importance(self, code: str) -> float:
        """Rough size of an airport: number of routes (its own, or half of its city's)."""
        a = self._airports.get((code or "").upper())
        own = self._routes.get((code or "").upper(), 0)
        return max(own, self._city_routes.get(a.city_code, 0) / 2 if a else 0)

    def main_airport(self, code: str) -> str:
        """The busiest airport of a city (MIA for Miami, not the business-jet field next door)."""
        return max(self.airports_of(code), key=self.importance)

    def search_airports(self, query: str, limit: int = 8) -> list[Airport]:
        q = query.strip().lower()
        if len(q) < 2:
            return []
        exact = [a for a in self._airports.values() if a.code.lower() == q]
        named = sorted((a for a in self._airports.values() if a.code.lower() != q and q in a.name.lower()),
                       key=lambda a: (not a.name.lower().startswith(q), a.name))
        return (exact + named)[:limit]

    def airline(self, code: str) -> str:
        return self._airlines.get((code or "").upper(), code)

    def countries(self) -> list[tuple[str, str]]:
        return sorted(self._countries.items(), key=lambda kv: kv[1])

    def search(self, query: str, limit: int = 10, airports_only: bool = True) -> list[City]:
        q = fold(query)
        if not q:
            return []
        exact, prefix, contains = [], [], []
        for c in self._cities.values():
            if airports_only and not c.has_airport:
                continue
            names = self._folded.get(c.code, ())
            if c.code.lower() == q:
                exact.append(c)
            elif any(n.startswith(q) for n in names):
                prefix.append(c)
            elif any(q in n for n in names) or q in fold(c.country):
                contains.append(c)
        # Same-named towns: the busier one first (Barcelona, Spain before Barcelona, Venezuela).
        rank = lambda c: (c.name, -self._city_routes.get(c.code, 0))  # noqa: E731
        return (exact + sorted(prefix, key=rank) + sorted(contains, key=rank))[:limit]


def load_directory(data_dir: Path, client: httpx.Client | None = None) -> Directory:
    """Use the cached copy when fresh; fall back to a stale cache, then to empty tables."""
    cache = data_dir / "directory"
    cache.mkdir(parents=True, exist_ok=True)
    tables: dict[str, list[dict]] = {}
    own_client = client is None
    client = client or httpx.Client(timeout=30)
    try:
        for name in ("cities", "countries", "airlines", "airports"):
            path = cache / f"{name}.json"
            fresh = path.exists() and time.time() - path.stat().st_mtime < REFRESH_SECONDS
            if not fresh:
                try:
                    resp = client.get(DIRECTORY_URL.format(name=name))
                    resp.raise_for_status()
                    path.write_bytes(resp.content)
                except (httpx.HTTPError, OSError) as exc:
                    log.warning("could not refresh %s directory: %s", name, exc)
            try:
                tables[name] = json.loads(path.read_text()) if path.exists() else []
            except (OSError, ValueError) as exc:
                log.warning("unreadable %s directory cache: %s", name, exc)
                tables[name] = []
        names = {lang: _local_names(cache, client, lang) for lang in LANGS}
    finally:
        if own_client:
            client.close()
    return Directory(tables["cities"], tables["countries"], tables["airlines"], tables["airports"],
                     _route_counts(cache, None if own_client else client), names)


def _local_names(cache: Path, client: httpx.Client, lang: str) -> dict[str, dict[str, str]]:
    """City and country names in one language, kept as a small {code: name} summary and refreshed weekly."""
    path = cache / f"names-{lang}.json"
    if path.exists() and time.time() - path.stat().st_mtime < REFRESH_SECONDS:
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            pass
    try:
        out = {}
        for name in ("cities", "countries"):
            resp = client.get(LOCAL_URL.format(lang=lang, name=name))
            resp.raise_for_status()
            out[name] = {r["code"]: r["name"] for r in resp.json() if r.get("code") and r.get("name")}
        path.write_text(json.dumps(out, ensure_ascii=False))
        return out
    except (httpx.HTTPError, ValueError, OSError) as exc:
        log.warning("could not refresh %s names: %s", lang, exc.__class__.__name__)
        try:
            return json.loads(path.read_text()) if path.exists() else {}
        except (OSError, ValueError):
            return {}


def _route_counts(cache: Path, client: httpx.Client | None) -> dict[str, int]:
    """Routes per airport from the 14 MB routes directory, kept as a small summary and refreshed weekly."""
    path = cache / "route-counts.json"
    if path.exists() and time.time() - path.stat().st_mtime < REFRESH_SECONDS:
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            pass
    own = client is None
    client = client or httpx.Client(timeout=60)
    try:
        resp = client.get(DIRECTORY_URL.format(name="routes"))
        resp.raise_for_status()
        counts: dict[str, int] = {}
        for r in resp.json():
            for k in ("departure_airport_iata", "arrival_airport_iata"):
                if r.get(k):
                    counts[r[k]] = counts.get(r[k], 0) + 1
        path.write_text(json.dumps(counts))
        return counts
    except (httpx.HTTPError, ValueError, OSError) as exc:
        log.warning("could not refresh routes directory: %s", exc.__class__.__name__)
        try:
            return json.loads(path.read_text()) if path.exists() else {}
        except (OSError, ValueError):
            return {}
    finally:
        if own:
            client.close()
