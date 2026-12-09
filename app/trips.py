"""Application service: real itineraries checked against the traveller profile, multimodal plans, hotels."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app import geo, rules
from app.i18n import tr
from app.context import current_user
from app.db import Repository
from app.models import FlightResults, Offer, Profile, SearchParams
from app.service import SearchTooBroad
from app.places import Places
from app.presenter import duration, flag, money, short_date
from app.sources import SourceError
from app.sources.fx import FixedRates, Rates
from app.sources.google import CalendarQuery, FlightQuery, GoogleProvider, HotelQuery
from app.sources.transit import EstimateRouter, GroundRoute, Place
from app.sources.transit import estimate as transit_estimate

MAX_CALENDAR_CALLS = 9
MODE_ICONS = {"BUS": "🚌", "COACH": "🚌", "TRAM": "🚋", "SUBWAY": "🚇", "METRO": "🚇", "FERRY": "⛴", "RAIL": "🚆",
              "REGIONAL_RAIL": "🚆", "REGIONAL_FAST_RAIL": "🚆", "LONG_DISTANCE": "🚄", "HIGHSPEED_RAIL": "🚄", "NIGHT_RAIL": "🚆"}
LEVELS = {"low": "Цена ниже обычной: хороший момент брать",
          "typical": "Обычная цена для этого направления",
          "high": "Цена выше обычной: можно подождать"}  # translated at render time


# Staying near the airport on a long layover.
OFF_PLANE = timedelta(minutes=40)  # landing to the first bus: taxiing, the walk, passport control
AIRPORT_BEFORE = timedelta(hours=3)  # be back at the airport this long before the next flight
CHECKOUT = time(12)  # most hotels ask guests to leave by noon
ROUTE_FROM_KM = 2.0  # closer than this, walk or take the hotel shuttle
MAX_EARLY = timedelta(hours=2)  # a ride that lands the traveller at the airport even earlier is worse than a taxi


def stay_window(arrive_hotel: datetime, leave_hotel: datetime, checkout: datetime | None) -> dict:
    """How long the stay is and how long one waits after checkout; all times in one zone."""
    out = {"hours": round((leave_hotel - arrive_hotel).total_seconds() / 3600, 1), "after_checkout_minutes": 0}
    if checkout and leave_hotel > checkout:
        out["after_checkout_minutes"] = int((leave_hotel - checkout).total_seconds() // 60)
    return out


class TripService:
    def __init__(self, google: GoogleProvider, places: Places, repo: Repository):
        self.google = google
        self.places = places
        self.repo = repo
        self.visa_table = None  # Passport Index data, set at startup
        self.router = EstimateRouter()  # ground legs; Transitous in production
        self.fx: Rates = FixedRates()  # live rates in production
        self.flights = None  # FlightService, for the free fare sources (cache, low-cost airlines)

    # --- queries -----------------------------------------------------------
    def _exclusions(self, profile: Profile) -> tuple[str, ...]:
        by_country = defaultdict(list)
        for a in self.places.airports():
            by_country[a.country_code].append(a.code)
        blocked = rules.transit_blocklist(profile, {c: by_country[c] for c in ("US", "CA", "GB") if c in by_country})
        # Google limits the list; the main hubs are what matters for connections.
        return tuple(sorted(blocked)[:40])

    def query(self, origin: str, destinations: list[str], depart: date, ret: date | None, adults: int,
              currency: str, max_stops: int | None, profile: Profile, return_from: str = "") -> FlightQuery:
        return FlightQuery(
            return_from=",".join(self.places.airports_of(return_from)) if return_from and ret else "",
            origin=",".join(self.places.airports_of(origin)),
            destinations=tuple(dict.fromkeys(a for d in destinations for a in self.places.airports_of(d))),
            depart=depart, return_date=ret, adults=adults,
            currency=currency, max_stops=max_stops, min_layover=profile.min_layover_minutes,
            max_layover=profile.max_layover_minutes, bags=profile.carry_on_bags, exclude_conns=self._exclusions(profile),
        )

    # --- views -------------------------------------------------------------
    def _place(self, code: str) -> tuple[str, str]:
        city = self.places.city(code)
        a = self.places.airport(code)
        name = city.name if city else (a.name if a else code)
        return name, (city.country_code if city else (a.country_code if a else ""))

    def itinerary_view(self, chk: rules.ItineraryCheck) -> dict:
        it = chk.itinerary
        segs = []
        for s in it.segments:
            fc, _ = self._place(s.from_code)
            tc, _ = self._place(s.to_code)
            segs.append({
                "from": s.from_code, "from_city": fc, "to": s.to_code, "to_city": tc,
                "dep_time": s.depart_at.strftime("%H:%M"), "arr_time": s.arrive_at.strftime("%H:%M"),
                "dep_date": short_date(s.depart_at), "arr_date": short_date(s.arrive_at),
                "next_day": s.arrive_at.date() > s.depart_at.date(),
                "airline": s.airline, "flight_number": s.flight_number, "airplane": s.airplane, "logo": s.airline_logo,
                "duration_text": duration(s.minutes),
            })
        lays = []
        for i, c in enumerate(chk.layovers):
            city, cc = self._place(c.layover.airport)
            arrive = it.segments[i].arrive_at
            lays.append({
                "airport": c.layover.airport, "city": city, "flag": flag(cc or c.country),
                "minutes": c.layover.minutes, "text": duration(c.layover.minutes), "overnight": c.layover.overnight,
                "too_short": c.too_short, "too_long": c.too_long, "change_to": c.layover.next_airport if c.layover.changes_airport else "",
                "visa": c.visa.status, "visa_note": c.visa.note, "needs_hotel": c.needs_hotel,
                "arrive_date": arrive.date().isoformat(),
                "arrive_at": arrive.isoformat(timespec="minutes"),
                "next_depart_at": it.segments[i + 1].depart_at.isoformat(timespec="minutes"),
                "nights": max(1, (it.segments[i + 1].depart_at.date() - arrive.date()).days),
            })
        dest_name, dest_cc = self._place(it.destination)
        return {
            "ok": chk.ok, "price": it.price,
            "price_text": money(it.price, it.currency) if it.price is not None else "—",
            "duration_text": duration(it.total_minutes), "stops": len(it.layovers),
            "origin": it.origin, "destination": it.destination, "destination_city": dest_name, "flag": flag(dest_cc),
            "segments": segs, "layovers": lays, "warnings": chk.warnings,
            "entry": {"status": chk.entry.status, "note": chk.entry.note},
            "departure_token": it.departure_token,
            "airlines": sorted({s.airline for s in it.segments if s.airline}),
        }

    def results_view(self, res: FlightResults, profile: Profile) -> dict:
        checked = [rules.check(it, profile, self.places, self.visa_table) for it in res.itineraries]
        views = [self.itinerary_view(c) for c in checked]
        views.sort(key=lambda v: (not v["ok"], v["price"] if v["price"] is not None else 1e12))
        return {
            "google_url": res.google_url,
            "insight": {"level": res.price_level, "text": tr(LEVELS[res.price_level]) if res.price_level in LEVELS else "",
                        "low": res.typical_low, "high": res.typical_high},
            "itineraries": views,
            "ok_count": sum(v["ok"] for v in views),
        }

    # --- use cases ---------------------------------------------------------
    async def check_flights(self, origin: str, destinations: list[str], depart: date, ret: date | None, adults: int = 1,
                            currency: str = "cad", max_stops: int | None = None, departure_token: str = "",
                            return_from: str = "") -> dict:
        profile = self.repo.get_profile(current_user.get())
        q = self.query(origin, destinations, depart, ret, adults, currency, max_stops, profile, return_from)
        view = self.results_view(await self.google.flights(q, departure_token), profile)
        view["profile"] = {"min_layover": duration(profile.min_layover_minutes), "bags": profile.carry_on_bags}
        return view

    async def _cheapest_google(self, origin: str, dests: list[str], depart: date, ret: date | None, adults: int,
                               currency: str) -> tuple[float | None, str]:
        """Cheapest itinerary that fits the profile's rules (any, if none does), and Google's link for it."""
        v = await self.check_flights(origin, dests, depart, ret, adults, currency)
        prices = [i["price"] for i in v["itineraries"] if i["ok"] and i["price"]] or \
                 [i["price"] for i in v["itineraries"] if i["price"]]
        return (min(prices) if prices else None), v.get("google_url", "")

    async def _cheapest_free(self, origin: str, dests: list[str], depart: date, ret: date | None, adults: int,
                             currency: str) -> float | None:
        nights = (ret - depart).days if ret else 0
        p = SearchParams(origins=[origin], destinations=dests, trip_type="round_trip" if ret else "one_way",
                         depart_from=depart, depart_to=depart, min_nights=nights, max_nights=nights,
                         passengers=adults, currency=currency)
        try:
            offers = await self.flights.search(p)
        except (SourceError, SearchTooBroad):
            return None
        return min((o.price for o in offers), default=None)

    async def nearby(self, origin: str, dests: list[str], depart: date, ret: date | None, adults: int = 1,
                     currency: str = "cad", google: bool = False) -> dict:
        """The same trip from bigger airports within driving range, counting the drive and parking.

        Free sources (fare cache, low-cost airlines) by default; Google Flights, one query per airport, when asked."""
        per_cad = await self.fx.rate("cad", currency)
        nights = (ret - depart).days if ret else None
        alts = geo.departure_alternatives(self.places, origin)

        async def price(code: str) -> tuple[float | None, str]:
            if google:
                return await self._cheapest_google(code, dests, depart, ret, adults, currency)
            return await self._cheapest_free(code, dests, depart, ret, adults, currency), ""

        results = await asyncio.gather(price(origin), *(price(a.airport.code) for a in alts), return_exceptions=True)
        ok = lambda r: r if not isinstance(r, BaseException) else (None, "")  # noqa: E731
        (home_pp, home_url), rest = ok(results[0]), [ok(r) for r in results[1:]]
        home_total = home_pp * adults if home_pp else None
        options = []
        for alt, (pp, url) in zip(alts, rest):
            city, cc = self._place(alt.airport.code)
            ground = round(geo.drive_cost_cad(alt.km, nights) * per_cad)
            total = pp * adults + ground if pp else None
            options.append({
                "airport": alt.airport.code, "city": city, "flag": flag(cc), "km": alt.km,
                "drive_text": duration(alt.minutes), "ground": ground, "ground_text": money(ground, currency),
                "flight_pp": pp, "flight_text": money(pp, currency) if pp else "",
                "total": total, "total_text": money(total, currency) if total else "",
                "saving": round(home_total - total) if total and home_total else None,
                "saving_text": money(home_total - total, currency) if total and home_total and home_total > total else "",
                "google_url": url,
            })
        options.sort(key=lambda o: (o["total"] is None, o["total"] or 0))
        return {"home": {"airport": origin, "price": home_pp, "total": home_total,
                         "total_text": money(home_total, currency) if home_total else "", "google_url": home_url},
                "options": options, "google": google, "parking_per_day": money(round(geo.PARKING_CAD_PER_DAY * per_cad), currency)}

    # Door-to-door ranking: a dollar is a dollar, an hour on the road is worth VALUE_OF_HOUR, a change TRANSFER_COST.
    VALUE_OF_HOUR = 20
    TRANSFER_COST = 25

    def _utc(self, local: datetime, airport_code: str) -> datetime:
        a = self.places.airport(airport_code)
        tz = ZoneInfo(a.tz) if a and a.tz else timezone.utc
        return local.replace(tzinfo=tz).astimezone(timezone.utc)

    @staticmethod
    def _local(t: datetime, tz: str) -> str:
        try:
            return t.astimezone(ZoneInfo(tz)).strftime("%H:%M") if tz else t.strftime("%H:%M")
        except (ZoneInfoNotFoundError, ValueError):
            return t.strftime("%H:%M")

    def _ground_view(self, g: GroundRoute, start_tz: str, end_tz: str) -> dict:
        return {
            "minutes": g.minutes, "text": duration(g.minutes), "transfers": g.transfers, "estimated": g.estimated,
            "typical": g.typical,
            "depart": self._local(g.depart, start_tz), "arrive": self._local(g.arrive, end_tz),
            "legs": [{"mode": l.mode, "icon": MODE_ICONS.get(l.mode, "🚌"), "name": l.name, "from": l.from_name,
                      "to": l.to_name, "depart": self._local(l.depart, start_tz), "arrive": self._local(l.arrive, end_tz)}
                     for l in g.legs],
        }

    async def plan(self, origin: str, depart: date, ret: date | None, adults: int = 1, currency: str = "cad",
                   radius_km: float = 400, max_stops: int | None = None, city: str | None = None,
                   place: Place | None = None) -> dict:
        """Fly into the destination or a bigger airport nearby, then train or bus; rank by money, time and changes."""
        profile = self.repo.get_profile(current_user.get())
        c = self.places.city(city) if city else None
        if place:
            lat, lon, dest_name, dest_cc, dest_tz = place.lat, place.lon, place.name, "", ""
        elif c and c.lat is not None:
            lat, lon, dest_name, dest_cc, dest_tz = c.lat, c.lon, c.name, c.country_code, c.tz
        else:
            return {"options": [], "google_url": "", "insight": {}}
        cands = geo.candidate_airports(self.places, lat, lon, radius_km, own_city=c.code if c else None)
        if not cands:
            return {"city": dest_name, "flag": flag(dest_cc), "options": [], "google_url": "", "insight": {}}
        if not dest_cc:
            dest_cc = cands[0][0].country_code
            dest_tz = cands[0][0].tz
        q = self.query(origin, [a.code for a, _ in cands], depart, ret, adults, currency, max_stops, profile)
        res = await self.google.flights(q)
        per_cad = await self.fx.rate("cad", currency)  # ground fares and the ranking weights are kept in CAD
        its = list(res.itineraries)
        # A search over several airports returns a capped list led by the cheapest ones, which can
        # crowd out the destination's own airport; ask for that one separately (one more search).
        own = [a.code for a, km in cands if km <= 25 or (c is not None and a.city_code == c.code)]
        got = {it.destination for it in its}
        missing = [code for code in own if code not in got]
        if missing:
            try:
                extra = await self.google.flights(self.query(origin, missing, depart, ret, adults, currency, max_stops, profile))
                its += extra.itineraries
            except SourceError:
                pass
        checked = [rules.check(it, profile, self.places, self.visa_table) for it in its]
        by_airport = defaultdict(list)
        for chk in checked:
            by_airport[chk.itinerary.destination].append(chk)

        async def option(a, km):
            flights = sorted(by_airport.get(a.code, []), key=lambda x: (not x.ok, x.itinerary.price or 1e12))
            if not flights:
                return None
            best = flights[0]
            it = best.itinerary
            land = self._utc(it.segments[-1].arrive_at, a.code)
            leave = self._utc(it.segments[0].depart_at, it.origin)
            # Time to get off the plane and out of the terminal before the first bus or train.
            ready = land + timedelta(minutes=40)
            try:
                g = await self.router.route((a.lat, a.lon), (lat, lon), ready)
            except SourceError:
                g = None
            g = g or transit_estimate((a.lat, a.lon), (lat, lon), ready)
            cost_one, curated = geo.ground_cost(self.places, a, c.code if c else None, km)
            ground_total = round(cost_one * per_cad) * adults * (2 if ret else 1)
            price = (it.price or 0) + ground_total
            door_minutes = int((g.arrive - leave).total_seconds() // 60)
            changes = len(it.layovers) + 1 + g.transfers  # plane to ground counts as a change too
            score = (price / adults + (self.VALUE_OF_HOUR * door_minutes / 60 + self.TRANSFER_COST * changes) * per_cad)
            # Other ways to the same airport, one per connection hub (via AMS vs via CPH...).
            hubs, alts = set(), []
            for chk in flights:
                sig = tuple(l.airport for l in chk.itinerary.layovers)
                if sig in hubs:
                    continue
                hubs.add(sig)
                alts.append({"via": list(sig), "price_text": money(chk.itinerary.price, currency) if chk.itinerary.price else "—",
                             "duration_text": duration(chk.itinerary.total_minutes), "ok": chk.ok})
            return {
                "airport": a.code, "airport_name": a.name, "flag": flag(a.country_code), "km": round(km),
                "own": km <= 25 or (c is not None and a.city_code == c.code),
                "flight": self.itinerary_view(best), "flights": [self.itinerary_view(x) for x in flights[:6]],
                "alternatives": alts[:4], "count": len(flights),
                "ground": self._ground_view(g, a.tz, dest_tz), "ground_cost_text": "≈ " + money(ground_total, currency),
                "ground_cost_curated": curated,
                "maps_url": f"https://www.google.com/maps/dir/?api=1&origin={quote_plus(a.name)}&destination={lat},{lon}&travelmode=transit",
                "price": round(price), "price_text": money(price, currency),
                "door_minutes": door_minutes, "door_text": duration(door_minutes),
                "arrive_local": self._local(g.arrive, dest_tz), "arrive_date": g.arrive.astimezone(ZoneInfo(dest_tz)).date().isoformat() if dest_tz else "",
                "changes": changes, "score": round(score), "ok": best.ok,
            }

        options = [o for o in await asyncio.gather(*(option(a, km) for a, km in cands)) if o]
        options.sort(key=lambda o: o["score"])
        if options:
            for key, tag in (("price", "cheapest"), ("door_minutes", "fastest"), ("changes", "fewest")):
                min(options, key=lambda o: (o[key], o["score"]))[tag] = True
            options[0]["best"] = True
        no_flights = [{"airport": a.code, "airport_name": a.name, "km": round(km)} for a, km in cands
                      if a.code not in {o["airport"] for o in options}]
        return {"city": dest_name, "flag": flag(dest_cc), "options": options, "no_flights": no_flights,
                "google_url": res.google_url, "insight": self.results_view(res, profile)["insight"],
                "roundtrip": bool(ret), "weights": {"hour": self.VALUE_OF_HOUR, "change": self.TRANSFER_COST}}

    async def geocode(self, text: str) -> list[dict]:
        return [{"name": p.name, "detail": p.detail, "lat": p.lat, "lon": p.lon} for p in await self.router.geocode(text)]

    async def calendar_offers(self, origin: str, destinations: list[str], start: date, end: date,
                              nights: list[int], currency: str) -> list[Offer]:
        """Google's per-day prices as offers: one call per destination, trip length and 90-day chunk."""
        chunks, d = [], start
        while d <= end:
            chunks.append((d, min(end, d + timedelta(days=89))))
            d += timedelta(days=90)
        jobs = [(dest, n, a, b) for dest in destinations for n in nights for a, b in chunks]
        if len(jobs) > MAX_CALENDAR_CALLS:
            raise SearchTooBroad(tr("Слишком много вариантов для календаря: {n} поисков Google (лимит {limit}). Убери направление или длительность.",
                                    n=len(jobs), limit=MAX_CALENDAR_CALLS))
        # Unlike flight search, Google's calendar returns nothing for a list of airports, so use one per side.
        org = self.places.main_airport(origin)

        async def one(dest: str, n: int, a: date, b: date) -> list[Offer]:
            prices = await self.google.calendar(CalendarQuery(org, self.places.main_airport(dest), a, b, n, currency))
            return [Offer(origin=origin, destination=dest, origin_airport=origin, destination_airport=dest,
                          depart_at=datetime.combine(p.outbound, datetime.min.time()),
                          return_at=datetime.combine(p.inbound, datetime.min.time()) if p.inbound else None,
                          price=p.price, currency=currency, stops=-1, return_stops=-1, source="google_calendar")
                    for p in prices]
        results = await asyncio.gather(*(one(*j) for j in jobs))
        return [o for r in results for o in r]

    async def hotels(self, airport: str, check_in: date, nights: int = 1, adults: int = 1, currency: str = "cad") -> dict:
        a = self.places.airport(airport)
        near = f"hotels near {a.name}" if a else f"hotels near {airport} airport"
        hotels = await self.google.hotels(HotelQuery(near=near, check_in=check_in, check_out=check_in + timedelta(days=nights),
                                                     adults=adults, currency=currency))
        out = []
        for h in hotels:
            km = geo.km_between(a.lat, a.lon, h.lat, h.lon) if a and h.lat is not None else None
            out.append({
                "name": h.name, "price": h.price, "price_text": money(h.price, currency) if h.price else "—",
                "rating": h.rating, "reviews": h.reviews, "stars": h.stars, "km": round(km, 1) if km is not None else None,
                "link": h.link, "thumbnail": h.thumbnail, "amenities": list(h.amenities),
            })
        for h, src in zip(out, hotels):
            h["lat"], h["lon"] = src.lat, src.lon
        # Cheap and close beats cheap and far: 1 km costs about as much as C$3 of taxi.
        out.sort(key=lambda h: (h["price"] or 1e9) + 3 * (h["km"] or 0))
        return {"airport": airport, "airport_name": a.name if a else airport, "hotels": out}

    async def _ground(self, a: tuple[float, float], b: tuple[float, float], depart: datetime) -> GroundRoute:
        try:
            g = await self.router.route(a, b, depart)
        except SourceError:
            g = None
        return g or transit_estimate(a, b, depart)

    async def _ground_by(self, a: tuple[float, float], b: tuple[float, float], deadline: datetime,
                         guess_minutes: int) -> tuple[GroundRoute, bool]:
        """A route that arrives by the deadline; (route, False) when public transport can't make it in time."""
        depart = deadline - timedelta(minutes=guess_minutes + 15)
        for _ in range(2):
            g = await self._ground(a, b, depart)
            # A bus that gets there hours early (the last one the night before) is no answer either.
            if deadline - MAX_EARLY <= g.arrive <= deadline:
                return g, True
            if g.arrive < deadline:
                break
            depart -= g.arrive - deadline + timedelta(minutes=15)
        # Usually night: no bus early enough. Count on a taxi.
        est = transit_estimate(a, b, deadline)
        late = deadline - timedelta(minutes=est.minutes)
        return transit_estimate(a, b, late), False

    async def hotel_route(self, airport: str, lat: float, lon: float, arrive: datetime, depart: datetime) -> dict:
        """Getting to a hotel after landing and back for the next flight, with checkout in mind.

        `arrive` and `depart` are local times at the airport, as flight schedules give them."""
        a = self.places.airport(airport)
        if not a:
            raise SourceError(tr("Неизвестный аэропорт {code}", code=airport))
        tz = a.tz or "UTC"
        zone = ZoneInfo(tz)
        port, hotel = (a.lat, a.lon), (lat, lon)
        there = await self._ground(port, hotel, self._utc(arrive, airport) + OFF_PLANE)
        deadline = self._utc(depart, airport) - AIRPORT_BEFORE
        back, on_time = await self._ground_by(hotel, port, deadline, there.minutes)
        # Overnight stays end at checkout on the day of the next flight; a day room has no such limit.
        checkout = datetime.combine(depart.date(), CHECKOUT, zone) if depart.date() > arrive.date() else None
        win = stay_window(there.arrive, back.depart, checkout.astimezone(timezone.utc) if checkout else None)
        maps = lambda f, t: (f"https://www.google.com/maps/dir/?api=1&origin={f[0]},{f[1]}"  # noqa: E731
                             f"&destination={t[0]},{t[1]}&travelmode=transit")
        return {
            "there": self._ground_view(there, tz, tz), "back": self._ground_view(back, tz, tz),
            "back_on_time": on_time,
            "be_at_airport": self._local(deadline, tz), "leave_by": self._local(back.depart, tz),
            "checkout": CHECKOUT.strftime("%H:%M") if checkout else "",
            "hours_text": duration(int(win["hours"] * 60)), "short_stay": win["hours"] < 4,
            "after_checkout_text": duration(win["after_checkout_minutes"]),
            "maps_there": maps(port, hotel), "maps_back": maps(hotel, port),
        }

    async def verify_offers(self, offers: list[Offer], p: SearchParams) -> list[dict | None]:
        """Re-check cached fares in Google Flights with the profile rules; one result per offer."""
        async def one(o: Offer) -> dict | None:
            if o.legs:  # separate tickets: Google would check a different, through-ticketed trip
                return None
            try:
                v = await self.check_flights(o.origin, [o.destination_airport or o.destination], o.depart_at.date(),
                                             o.return_at.date() if o.return_at else None, p.passengers, p.currency, p.max_stops)
            except SourceError as exc:  # one failed check must not break the daily report
                return {"error": str(exc)}
            ok = [i for i in v["itineraries"] if i["ok"]]
            return {"ok_count": len(ok), "price_text": ok[0]["price_text"] if ok else "",
                    "google_url": v["google_url"], "level": v["insight"]["level"]}
        return await asyncio.gather(*(one(o) for o in offers))
