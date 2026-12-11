"""Synthetic Google Flights / Hotels results for demo mode, shaped like the real parser output."""
from __future__ import annotations

import hashlib
import random
from datetime import datetime, time, timedelta

from app.models import FlightResults, Hotel, Itinerary, Layover, Segment
from app.sources.google import CalendarPrice, CalendarQuery, FlightQuery, HotelQuery, SitePrice

HUBS = ["MSP", "YYZ", "ORD", "DEN", "YYC", "YUL", "DFW", "JFK", "AMS", "FRA", "LHR", "IST", "MUC", "WAW"]
AIRLINES = [("AC", "Air Canada"), ("WS", "WestJet"), ("DL", "Delta"), ("UA", "United"), ("LO", "LOT"),
            ("LH", "Lufthansa"), ("KL", "KLM"), ("TK", "Turkish Airlines"), ("AA", "American")]


class DemoGoogle:
    name = "demo"

    async def flights(self, q: FlightQuery, departure_token: str = "") -> FlightResults:
        seed = int(hashlib.sha256(f"{q}|{departure_token}".encode()).hexdigest()[:12], 16)
        rng = random.Random(seed)
        back = bool(departure_token)
        its = []
        for dest in q.destinations:
            origin, target = ((q.return_from.split(",")[0] or dest), q.origin) if back else (q.origin, dest)
            day = q.return_date if back else q.depart
            base = rng.uniform(450, 1100)
            for _ in range(rng.randint(3, 5)):
                stops = rng.choice([0, 1, 1, 1, 2]) if q.max_stops is None else min(rng.choice([0, 1, 2]), q.max_stops)
                hubs = rng.sample([h for h in HUBS if h not in (origin, target)], stops)
                code, name = rng.choice(AIRLINES)
                t = datetime.combine(day, time(rng.choice([6, 7, 10, 13, 16, 19, 22]), rng.choice([0, 25, 50])))
                segs, lays = [], []
                points = [origin, *hubs, target]
                for i in range(len(points) - 1):
                    dur = rng.randint(80, 540)
                    arr = t + timedelta(minutes=dur)
                    segs.append(Segment(from_code=points[i], to_code=points[i + 1], depart_at=t, arrive_at=arr,
                                        airline=name, flight_number=f"{code} {rng.randint(100, 2999)}", minutes=dur,
                                        airplane=rng.choice(["Boeing 737", "Airbus A321", "Boeing 787", "Airbus A220"])))
                    if i < len(points) - 2:
                        wait = rng.choice([55, 75, 95, 130, 150, 185, 240, 420, 610, 780])
                        nxt = arr + timedelta(minutes=wait)
                        lays.append(Layover(airport=points[i + 1], next_airport=points[i + 1], minutes=wait,
                                            overnight=arr.date() != nxt.date()))
                        t = nxt
                # Apply the layover filter the way Google does, so demo results look like real ones.
                if any(not (q.min_layover <= l.minutes <= q.max_layover) for l in lays):
                    continue
                total = sum(s.minutes for s in segs) + sum(l.minutes for l in lays)
                price = base * (1.25 if stops == 0 else 1.0) * rng.uniform(0.85, 1.2) * q.adults
                if q.bags == 0:
                    price *= 0.9
                its.append(Itinerary(segments=tuple(segs), layovers=tuple(lays), price=round(price),
                                     currency=q.currency, total_minutes=total,
                                     departure_token="" if back or not q.return_date else f"demo-{dest}-{rng.randint(1, 9999)}"))
        its.sort(key=lambda i: i.price or 0)
        prices = [i.price for i in its if i.price]
        level = rng.choice(["low", "typical", "typical", "high"])
        return FlightResults(
            itineraries=its, google_url="https://www.google.com/travel/flights",
            price_level=level if prices else "",
            typical_low=round(min(prices) * 1.05) if prices else None, typical_high=round(max(prices) * 1.1) if prices else None,
        )

    async def hotels(self, q: HotelQuery) -> list[Hotel]:
        rng = random.Random(int(hashlib.sha256(str(q).encode()).hexdigest()[:12], 16))
        nights = max(1, (q.check_out - q.check_in).days)
        resort = "all inclusive" in q.near.lower()
        names = (["Riu Palace", "Iberostar Selection", "Barceló Maya", "Hyatt Ziva", "Grand Oasis", "Royalton Splash",
                  "Melia Paradisus", "Secrets Resort & Spa"] if resort else
                 ["Sunny loft with balcony", "Old town studio", "Two-bedroom flat by the river", "Cosy attic apartment",
                  "Family house with garden", "Bright flat near the station", "Tiny house", "Penthouse with terrace"] if q.rentals else
                 ["Airport Inn", "Park & Fly Hotel", "Ibis Budget Airport", "Moxy Airport", "Holiday Inn Express",
                  "Hilton Garden Inn Airport", "Capsule Sleep Pods", "Novotel Airport"])
        out = []
        for n in rng.sample(names, 6):
            stars = rng.choice([3, 4, 4, 5]) if resort else rng.choice([2, 3, 3, 4])
            if q.stars and stars not in q.stars:
                continue
            nightly = round(rng.uniform(170, 480) if resort else rng.uniform(55, 190))
            out.append(Hotel(name=n, price=nightly, total=nightly * nights, currency=q.currency,
                             rating=round(rng.uniform(3.6, 4.8), 1), reviews=rng.randint(80, 4200),
                             stars=None if q.rentals else stars, link="https://www.google.com/travel/hotels",
                             token=f"demo-{rng.randint(1000, 9999)}", kind="vacation rental" if q.rentals else "hotel",
                             amenities=("All-inclusive", "Pool", "Beach access", "Free Wi-Fi") if resort else ("Free Wi-Fi", "Airport shuttle")))
        return sorted(out, key=lambda h: h.price or 0)

    async def hotel_prices(self, q: HotelQuery, token: str) -> list[SitePrice]:
        rng = random.Random(int(hashlib.sha256(f"{q}|{token}".encode()).hexdigest()[:12], 16))
        nights = max(1, (q.check_out - q.check_in).days)
        sites = ["Vrbo", "Booking.com", "Expedia", "Hotels.com"] if q.rentals else ["Booking.com", "Expedia", "Hotels.com", "Agoda", "Trip.com"]
        base = rng.uniform(60, 200)
        out = []
        for site in rng.sample(sites, rng.randint(2, len(sites))):
            nightly = round(base * rng.uniform(0.92, 1.15))
            out.append(SitePrice(source=site, link="https://www.google.com/travel/hotels", nightly=nightly, total=nightly * nights))
        return sorted(out, key=lambda p: p.total or 0)

    async def calendar(self, q: CalendarQuery) -> list[CalendarPrice]:
        rng = random.Random(int(hashlib.sha256(f"{q.origin}{q.destination}{q.nights}".encode()).hexdigest()[:12], 16))
        base = rng.uniform(380, 900)
        out, d = [], q.start
        while d <= q.end:
            # Weekday pattern plus noise, like real fares: Tue/Wed cheap, Fri/Sun dear.
            wd = [0.92, 0.85, 0.87, 0.97, 1.12, 1.03, 1.15][d.weekday()]
            price = round(base * wd * rng.uniform(0.88, 1.14) * (1 + 0.012 * (q.nights or 0)))
            out.append(CalendarPrice(outbound=d, inbound=d + timedelta(days=q.nights) if q.nights else None, price=price))
            d += timedelta(days=1)
        lo = min(p.price for p in out) if out else 0
        return [CalendarPrice(p.outbound, p.inbound, p.price, p.price <= lo * 1.05) for p in out]

    async def credits_left(self) -> int | None:
        return None
