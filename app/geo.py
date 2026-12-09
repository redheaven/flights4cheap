"""Pure: distances, nearby airports and ground-transfer estimates."""
from __future__ import annotations

import math
from dataclasses import dataclass
from urllib.parse import quote_plus

from app.places import Airport, Places


@dataclass(frozen=True)
class GroundLeg:
    from_code: str
    to_city: str
    km: float
    minutes: int
    cost_cad: float
    mode: str
    curated: bool
    maps_url: str
    rome2rio_url: str


# Well-known transfers where the airport-to-city trip is cheap and frequent (CAD, one way, approximate).
CURATED = {
    ("VIE", "BTS"): (60, 15, "автобус Flixbus/Regiojet или поезд"),
    ("BUD", "BTS"): (170, 35, "автобус или поезд через Будапешт"),
    ("VIE", "BRQ"): (130, 30, "автобус Regiojet"),
    ("PRG", "BRQ"): (150, 25, "поезд или автобус"),
    ("KRK", "KTW"): (90, 20, "автобус"),
    ("WAW", "LCJ"): (120, 25, "поезд"),
    ("BER", "LEJ"): (100, 30, "поезд"),
    ("MUC", "SZG"): (120, 45, "поезд или автобус"),
    ("ZRH", "BSL"): (75, 50, "поезд"),
    ("MXP", "TRN"): (120, 30, "автобус"),
    ("BCN", "GRO"): (80, 25, "автобус или поезд"),
    ("LIS", "OPO"): (180, 35, "поезд или автобус"),
    ("BUD", "VIE"): (160, 30, "поезд или автобус"),
    ("YYZ", "YHM"): (70, 25, "автобус/такси"),
    ("SEA", "YVR"): (220, 60, "поезд Amtrak или автобус"),
    ("CUN", "TQO"): (120, 40, "автобус ADO"),
}


def km_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearby_airports(places: Places, city_code: str, radius_km: float = 300, limit: int = 5) -> list[tuple[Airport, float]]:
    """Airports within radius of the city, the city's own airports first, then by distance."""
    city = places.city(city_code)
    if not city or city.lat is None:
        own = places.airport(city_code)
        return [(own, 0.0)] if own else []
    found = []
    for a in places.airports():
        d = km_between(city.lat, city.lon, a.lat, a.lon)
        if d <= radius_km:
            found.append((a, 0.0 if a.city_code == city.code else d))
    found.sort(key=lambda x: (x[1] > 0, x[1]))
    return found[:limit]


def candidate_airports(places: Places, lat: float, lon: float, radius_km: float, own_city: str | None = None,
                       limit: int = 6) -> list[tuple[Airport, float]]:
    """Airports worth flying into for a destination point.

    The destination's own airports always count; beyond that, bigger airports win over closer
    small ones (Oslo beats a regional strip for Trondheim), and tiny airfields are skipped."""
    found = [(a, km_between(lat, lon, a.lat, a.lon)) for a in places.airports()]
    found = [(a, d) for a, d in found if d <= radius_km]
    own = [(a, d) for a, d in found if (own_city and a.city_code == own_city) or d <= 25]
    others = [(a, d) for a, d in found if (a, d) not in own and places.importance(a.code) >= 5]
    others.sort(key=lambda x: -(math.log1p(places.importance(x[0].code)) - x[1] / 250))
    picked = own[:2] + others[: max(0, limit - len(own[:2]))]
    return sorted(picked, key=lambda x: x[1])


def ground_cost(places: Places, airport: Airport, city_code: str | None, km: float) -> tuple[float, bool]:
    """Approximate one-way ground fare in CAD and whether it comes from the curated table."""
    curated = CURATED.get((airport.code, city_code)) or CURATED.get((airport.city_code, city_code)) if city_code else None
    if curated:
        return float(curated[1]), True
    return round(max(6.0, km * 1.25 * 0.11)), False


def nearby_cities(places: Places, code: str, radius_km: float, limit: int = 4) -> list[str]:
    """City codes with airports within radius of the given city or airport, nearest first, excluding itself."""
    if radius_km <= 0:
        return []
    own = places.airport(code)
    home = own.city_code if own else code
    out: list[str] = []
    for a, _ in nearby_airports(places, home, radius_km, limit=50):
        if a.city_code != home and a.city_code not in out:
            out.append(a.city_code)
    return out[:limit]


def ground_leg(places: Places, airport: Airport, city_code: str, km: float) -> GroundLeg | None:
    """None when the airport serves the city itself."""
    if airport.city_code == city_code:
        return None
    city = places.city(city_code)
    city_name = city.name if city else city_code
    curated = CURATED.get((airport.code, city_code)) or CURATED.get((airport.city_code, city_code))
    if curated:
        minutes, cost, mode = curated
    else:
        # Rough intercity bus/train estimate; good enough to rank options, not to budget to the dollar.
        minutes = int(30 + km / 75 * 60)
        cost = max(12.0, km * 0.12)
        mode = "автобус или поезд (оценка)"
    road_km = km * 1.25  # straight line to road distance
    return GroundLeg(
        from_code=airport.code, to_city=city_name, km=round(road_km), minutes=minutes, cost_cad=round(cost),
        mode=mode, curated=bool(curated),
        maps_url=f"https://www.google.com/maps/dir/?api=1&origin={quote_plus(airport.name)}"
                 f"&destination={quote_plus(city_name)}&travelmode=transit",
        rome2rio_url=f"https://www.rome2rio.com/map/{quote_plus(airport.name)}/{quote_plus(city_name)}",
    )


# Driving to a bigger airport instead of flying from home (Winnipeg -> Minneapolis, Fargo, Grand Forks).
DRIVE_KMH = 85  # highway average with a stop or two
CAR_CAD_PER_KM = 0.15  # fuel and wear for the whole car, not per person
PARKING_CAD_PER_DAY = 15


@dataclass(frozen=True)
class DriveOption:
    airport: Airport
    km: float  # by road
    minutes: int  # one way


def departure_alternatives(places: Places, origin: str, radius_km: float = 800, limit: int = 3) -> list[DriveOption]:
    """Airports within driving range worth the drive, one per city, best first: size matters more than distance
    (a hub 700 km away often beats a regional field next door).

    Worth it means bigger than home, or across a border, where fares differ (US airports near Winnipeg);
    a smaller airport in the same country (northern regional strips) has nothing cheaper to offer."""
    home = places.airport(origin)
    home_city = home.city_code if home else origin
    home_size = places.importance(home.code if home else origin)
    home_country = places.country_of(home_city)
    c = places.city(home_city)
    lat, lon = (c.lat, c.lon) if c and c.lat is not None else ((home.lat, home.lon) if home else (None, None))
    if lat is None:
        return []
    best: dict[str, tuple[float, Airport, float]] = {}
    for a in places.airports():
        size = places.importance(a.code)
        if a.city_code == home_city or size < 8 or (size < home_size and a.country_code == home_country):
            continue
        d = km_between(lat, lon, a.lat, a.lon)
        if d > radius_km:
            continue
        score = math.log1p(places.importance(a.code)) - d / 300
        if a.city_code not in best or score > best[a.city_code][0]:
            best[a.city_code] = (score, a, d)
    picked = sorted(best.values(), key=lambda x: -x[0])[:limit]
    return [DriveOption(a, round(d * 1.2), int(d * 1.2 / DRIVE_KMH * 60)) for _, a, d in picked]


def drive_cost_cad(road_km: float, nights: int | None) -> float:
    """Driving there and back plus parking for the trip; one way means a drop-off, so just the drive."""
    if nights is None:
        return round(road_km * 2 * CAR_CAD_PER_KM)  # someone drives you and comes back
    return round(road_km * 2 * CAR_CAD_PER_KM + PARKING_CAD_PER_DAY * (nights + 1))
