"""Synthetic fares so the UI and reports can be tried before getting an API token."""
from __future__ import annotations

import calendar
import hashlib
import random
from datetime import date, datetime, time, timedelta

from app.models import Offer
from app.sources import SourceQuery

# (city, base round-trip fare in CAD, typical one-stop flight minutes)
ROUTES = [
    ("CUN", 620, 330), ("PVR", 650, 360), ("SJD", 700, 380), ("MEX", 560, 420), ("PUJ", 780, 480),
    ("MBJ", 720, 450), ("HAV", 690, 470), ("LAS", 380, 180), ("PHX", 410, 190), ("LAX", 430, 240),
    ("YVR", 330, 160), ("YYC", 240, 95), ("YYZ", 300, 150), ("YUL", 360, 170), ("YHZ", 450, 260),
    ("SEA", 420, 230), ("MCO", 520, 330), ("MIA", 560, 360), ("NYC", 480, 280), ("HNL", 890, 600),
    ("LON", 980, 600), ("PAR", 1040, 620), ("REK", 920, 520), ("LIS", 1080, 640), ("BCN", 1120, 660),
    ("TYO", 1350, 900), ("BKK", 1450, 1200), ("SJO", 760, 470), ("LIR", 740, 480), ("DEN", 390, 150),
]
AIRLINES = ["AC", "WS", "F8", "UA", "DL", "AA", "TS", "WG"]


class DemoSource:
    name = "demo"

    def __init__(self, day: date | None = None):
        self._day = day  # fixed seed for tests; by default prices drift daily

    async def fetch(self, query: SourceQuery) -> list[Offer]:
        year, month = map(int, query.month.split("-"))
        days = calendar.monthrange(year, month)[1]
        # Seeded by today's date so prices drift day to day, like the real thing.
        seed = f"{self._day or date.today()}|{query}"
        rng = random.Random(int(hashlib.sha256(seed.encode()).hexdigest()[:12], 16))
        routes = [r for r in ROUTES if query.destination in (None, r[0])]
        offers = []
        for city, base, minutes in routes:
            for _ in range(rng.randint(2, 6)):
                day = rng.randint(1, days)
                depart = datetime.combine(date(year, month, day), time(rng.choice([6, 7, 9, 12, 15, 18, 21]), rng.choice([0, 15, 30, 45])))
                stops = 0 if query.direct_only else rng.choice([0, 0, 1, 1, 1, 2])
                fare = base * rng.uniform(0.7, 1.35) * (1.15 if stops == 0 else 1.0)
                ret = None
                if not query.one_way:
                    ret = depart + timedelta(days=rng.randint(2, 16), hours=rng.randint(-6, 6))
                else:
                    fare *= 0.6
                airline = rng.choice(AIRLINES)
                offers.append(Offer(
                    origin=query.origin,
                    destination=city,
                    origin_airport=query.origin,
                    destination_airport=city,
                    depart_at=depart,
                    return_at=ret,
                    price=round(fare),
                    currency=query.currency,
                    airline=airline,
                    flight_number=str(rng.randint(100, 2999)),
                    stops=stops,
                    return_stops=stops if ret else 0,
                    duration_minutes=int(minutes * (0.75 if stops == 0 else 1 + 0.35 * stops)),
                    return_duration_minutes=int(minutes * (1 + 0.3 * stops)) if ret else 0,
                    link="",
                    source="demo",
                ))
        return offers
