"""Pure: travel statistics from trips the user actually took."""
from __future__ import annotations

from app.geo import km_between
from app.places import Places

import math

EARTH_KM = 40075
GROUND_DETOUR = 1.25  # roads and rails are longer than a straight line


def flag_to_iso(flag: str) -> str:
    """🇸🇰 -> SK; empty when it isn't a two-letter flag."""
    letters = [chr(ord(ch) - 0x1F1E6 + 65) for ch in flag or "" if 0x1F1E6 <= ord(ch) <= 0x1F1FF]
    return "".join(letters) if len(letters) == 2 else ""


def find_option(result: dict, airport: str | None) -> dict | None:
    opts = result.get("options") or []
    if airport:
        return next((o for o in opts if o.get("airport") == airport), None)
    return opts[0] if opts else None


def option_key(option: dict) -> dict:
    """What identifies a chosen variant across refreshes: its airport and its flights."""
    fl = option.get("flight") or {}
    return {"airport": option.get("airport"),
            "flights": [f"{s.get('airline', '')} {s.get('flight_number', '')}".strip() for s in fl.get("segments", [])]}


def trip_from_option(option: dict, result: dict, roundtrip: bool, places: Places) -> dict:
    """Distances, time and countries for one taken variant; a round trip counts the way back the same."""
    mult = 2 if roundtrip else 1
    fl = option.get("flight") or {}
    segs = fl.get("segments") or []
    flight_km = 0.0
    for s in segs:
        a, b = places.airport(s.get("from", "")), places.airport(s.get("to", ""))
        if a and b:
            flight_km += km_between(a.lat, a.lon, b.lat, b.lon)
    ground_km = (option.get("km") or 0) * GROUND_DETOUR if (option.get("ground") or {}).get("legs") or (option.get("km") or 0) > 3 else 0
    dest = flag_to_iso(result.get("flag", ""))
    arrival = places.country_of(option.get("airport", ""))
    visited = sorted({c for c in (dest, arrival) if c})
    transit = sorted({places.country_of(l.get("airport", "")) for l in fl.get("layovers", [])} - set(visited) - {""})
    return {
        "dest_name": result.get("city", ""), "airport": option.get("airport"),
        "flight_km": round(flight_km * mult), "ground_km": round(ground_km * mult),
        "flights": len(segs) * mult, "minutes": int(option.get("door_minutes") or 0) * mult,
        "price": option.get("price"), "price_text": option.get("price_text"),
        "countries": visited, "transit": transit, "roundtrip": roundtrip,
    }


# Equal Earth, the same projection and scale static/world.json was drawn with (1000 units wide).
_A1, _A2, _A3, _A4 = 1.340264, -0.081106, 0.000893, 0.003796
_XMAX, _YMAX = 2.70644, 1.31731
_SCALE = 1000 / (2 * _XMAX)


def map_xy(lat: float, lon: float) -> tuple[float, float]:
    lam, phi = math.radians(lon), math.radians(lat)
    th = math.asin(math.sqrt(3) / 2 * math.sin(phi))
    t2 = th * th
    t6 = t2 ** 3
    x = 2 * math.sqrt(3) * lam * math.cos(th) / (3 * (9 * _A4 * t6 * t2 + 7 * _A3 * t6 + 3 * _A2 * t2 + _A1))
    y = _A4 * th * t6 * t2 + _A3 * th * t6 + _A2 * th * t2 + _A1 * th
    return round((x + _XMAX) * _SCALE, 1), round((_YMAX - y) * _SCALE, 1)


def group_places(manual: set[str], cities: list[dict], trip_countries: set[str], country_name) -> list[dict]:
    """Visited countries, each with the cities marked in it, sorted by name; country_name(code) gives the display name."""
    codes = set(manual) | trip_countries | {c["country_code"] for c in cities if c.get("country_code")}
    groups = [{"code": cc, "name": country_name(cc), "manual": cc in manual, "trips": cc in trip_countries,
               "cities": sorted(({"code": c["code"], "name": c["name"]} for c in cities if c.get("country_code") == cc),
                                key=lambda c: c["name"])}
              for cc in codes]
    return sorted(groups, key=lambda g: g["name"])


def summarize(trips: list[dict], manual: set[str], home_country: str, cities: list[dict] | None = None) -> dict:
    cities = cities or []
    flight_km = sum(t.get("flight_km", 0) for t in trips)
    ground_km = sum(t.get("ground_km", 0) for t in trips)
    visited = set(manual) | {c["country_code"] for c in cities if c.get("country_code")}
    transit: set[str] = set()
    for t in trips:
        visited |= set(t.get("countries", []))
        transit |= set(t.get("transit", []))
    transit -= visited
    countries = {c: "visited" for c in visited}
    countries.update({c: "transit" for c in transit})
    if home_country:
        countries[home_country] = "home"
    longest = max(trips, key=lambda t: t.get("flight_km", 0) + t.get("ground_km", 0), default=None)
    return {
        "trips": len(trips), "flight_km": flight_km, "ground_km": ground_km, "total_km": flight_km + ground_km,
        "around_earth": round((flight_km + ground_km) / EARTH_KM, 2),
        "flights": sum(t.get("flights", 0) for t in trips), "hours": round(sum(t.get("minutes", 0) for t in trips) / 60),
        "countries": countries, "visited_count": len(visited | ({home_country} if home_country else set())),
        "cities": [{**c, "xy": map_xy(c["lat"], c["lon"]) if c.get("lat") is not None else None} for c in cities],
        "longest": {"name": longest["name"], "km": longest.get("flight_km", 0) + longest.get("ground_km", 0)} if longest else None,
    }
