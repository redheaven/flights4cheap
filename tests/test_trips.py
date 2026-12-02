from datetime import date, datetime, timedelta

import pytest

from app import geo, rules
from app.dates import date_matrix
from app.models import Itinerary, Layover, Profile, Segment
from app.sources.google import FlightQuery, flight_params, parse_flights, parse_hotels
from app.visas import hint
from tests.conftest import make_offer

UA = Profile()  # Ukrainian passport, Canadian and US visas, 2h minimum layover


def itin(*lays: Layover, dest="CUN"):
    hops = ["YWG", *[l.airport for l in lays], dest]
    segs = tuple(Segment(from_code=a, to_code=b, depart_at=datetime(2027, 1, 10, 8), arrive_at=datetime(2027, 1, 10, 10))
                 for a, b in zip(hops, hops[1:]))
    return Itinerary(segments=segs, layovers=lays, price=600, currency="cad")


# --- visas ---------------------------------------------------------------
@pytest.mark.parametrize("country,status", [
    ("US", "ok"), ("CA", "ok"), ("AT", "ok"), ("TR", "ok"), ("GB", "check"), ("MX", "check"), ("JP", "check"),
])
def test_visa_hints_for_ukrainian_passport_with_us_ca_visas(country, status):
    assert hint(country, "UA", ["CA", "US"], transit=True).status == status


def test_us_transit_without_visa_is_blocked():
    assert hint("US", "UA", [], transit=True).status == "visa"
    assert "паспортный контроль" in hint("US", "UA", ["US"], transit=True).note


# --- rules ---------------------------------------------------------------
def test_short_layover_fails(places):
    chk = rules.check(itin(Layover(airport="MSP", minutes=75)), UA, places)
    assert not chk.ok and chk.layovers[0].too_short


def test_two_hour_layover_in_us_with_visa_passes(places):
    chk = rules.check(itin(Layover(airport="MSP", minutes=130)), UA, places)
    assert chk.ok and chk.layovers[0].visa.status == "ok"


def test_overnight_long_layover_suggests_hotel(places):
    chk = rules.check(itin(Layover(airport="VIE", minutes=9 * 60, overnight=True)), UA, places)
    assert chk.ok and chk.layovers[0].needs_hotel


def test_airport_change_is_warned(places):
    chk = rules.check(itin(Layover(airport="LHR", minutes=300, next_airport="LGW")), UA, places)
    assert any("Смена аэропорта" in w for w in chk.warnings)


def test_transit_blocklist_only_without_visa():
    assert rules.transit_blocklist(UA, {"US": ["MSP"], "GB": ["LHR"]}) == []
    no_visas = Profile(visas=[])
    assert rules.transit_blocklist(no_visas, {"US": ["MSP"], "GB": ["LHR"]}) == ["MSP", "LHR"]


# --- geo -----------------------------------------------------------------
def test_candidates_prefer_big_airports_over_small_close_ones():
    from app.places import Directory
    d = Directory(cities=[{"code": "TRD", "name": "Trondheim", "country_code": "NO", "coordinates": {"lat": 63.43, "lon": 10.39}}],
                  countries=[], airlines=[],
                  airports=[{"code": "TRD", "city_code": "TRD", "country_code": "NO", "name": "Vaernes", "coordinates": {"lat": 63.46, "lon": 10.92}},
                            {"code": "RRS", "city_code": "RRS", "country_code": "NO", "name": "Roros", "coordinates": {"lat": 62.58, "lon": 11.34}},
                            {"code": "MOL", "city_code": "MOL", "country_code": "NO", "name": "Molde", "coordinates": {"lat": 62.74, "lon": 7.26}},
                            {"code": "OSL", "city_code": "OSL", "country_code": "NO", "name": "Gardermoen", "coordinates": {"lat": 60.19, "lon": 11.10}}],
                  route_counts={"TRD": 80, "RRS": 0, "MOL": 10, "OSL": 333})
    picked = [a.code for a, _ in geo.candidate_airports(d, 63.43, 10.39, 500, own_city="TRD", limit=3)]
    assert "TRD" in picked and "OSL" in picked and "RRS" not in picked


def test_transitous_plan_parsing_picks_earliest_arrival():
    from app.sources.transit import parse_plan
    body = {"itineraries": [
        {"duration": 4140, "transfers": 1, "startTime": "2027-01-10T09:08:00Z", "endTime": "2027-01-10T10:17:00Z",
         "legs": [{"mode": "WALK", "startTime": "2027-01-10T09:00:00Z", "endTime": "2027-01-10T09:08:00Z"},
                  {"mode": "COACH", "routeShortName": "FlixBus 901", "from": {"name": "VIE"}, "to": {"name": "Bratislava"},
                   "startTime": "2027-01-10T09:08:00Z", "endTime": "2027-01-10T10:00:00Z"}]},
        {"duration": 3780, "transfers": 2, "startTime": "2027-01-10T09:08:00Z", "endTime": "2027-01-10T10:11:00Z", "legs": []},
    ]}
    r = parse_plan(body)
    assert r.minutes == 63 and r.transfers == 2
    assert parse_plan({"itineraries": []}) is None


def test_vienna_is_near_bratislava_and_has_curated_bus(places):
    near = geo.nearby_airports(places, "BTS", radius_km=300)
    codes = [a.code for a, _ in near]
    assert codes[0] == "BTS" and "VIE" in codes and "BUD" in codes
    vie, km = next((a, k) for a, k in near if a.code == "VIE")
    leg = geo.ground_leg(places, vie, "BTS", km)
    assert leg.curated and leg.minutes == 60 and "Bratislava" in leg.maps_url
    own = next(a for a, _ in near if a.code == "BTS")
    assert geo.ground_leg(places, own, "BTS", 0) is None


def test_uncurated_ground_leg_is_estimated(places):
    vie = places.airport("VIE")
    leg = geo.ground_leg(places, vie, "BUD", 220)
    assert not leg.curated and leg.minutes > 150 and leg.cost_cad >= 12


# --- dates ---------------------------------------------------------------
def test_date_matrix_weekdays_and_top():
    offers = [
        make_offer(depart="2027-01-12T08:00", ret="2027-01-19T08:00", price=400),  # Tue, 7 nights
        make_offer(depart="2027-01-12T09:00", ret="2027-01-19T09:00", price=450),  # same cell, pricier
        make_offer(depart="2027-01-15T08:00", ret="2027-01-22T08:00", price=700),  # Fri
        make_offer(depart="2027-01-15T08:00", ret=None, price=100),  # one-way ignored
    ]
    m = date_matrix(offers)
    assert len(m["cells"]) == 2 and m["nights"] == [7]
    assert m["depart_weekdays"][1]["median"] == 400 and m["depart_weekdays"][4]["median"] == 700
    assert m["top"][0].price == 400


# --- serpapi parsing -------------------------------------------------------
def test_flight_params_map_rules():
    q = FlightQuery(origin="YWG", destinations=("BTS", "VIE"), depart=date(2027, 5, 1), return_date=date(2027, 5, 15),
                    max_stops=1, min_layover=120, max_layover=600, bags=1, exclude_conns=("LHR",))
    p = flight_params(q)
    assert p["arrival_id"] == "BTS,VIE" and p["type"] == "1" and p["stops"] == "2"
    assert p["layover_duration"] == "120,600" and p["bags"] == "1" and p["exclude_conns"] == "LHR"


def test_parse_flights_and_hotels():
    body = {
        "search_metadata": {"google_flights_url": "https://www.google.com/travel/flights?x"},
        "price_insights": {"price_level": "low", "typical_price_range": [900, 1300]},
        "best_flights": [{
            "flights": [
                {"departure_airport": {"id": "YWG", "time": "2027-05-01 06:00"}, "arrival_airport": {"id": "YYZ", "time": "2027-05-01 09:40"},
                 "duration": 160, "airline": "Air Canada", "flight_number": "AC 260"},
                {"departure_airport": {"id": "YYZ", "time": "2027-05-01 18:10"}, "arrival_airport": {"id": "VIE", "time": "2027-05-02 09:05"},
                 "duration": 535, "airline": "Austrian", "flight_number": "OS 72", "overnight": True},
            ],
            "layovers": [{"duration": 510, "name": "Toronto Pearson", "id": "YYZ"}],
            "total_duration": 1205, "price": 1045, "departure_token": "tok",
        }],
        "other_flights": [{"flights": "garbage"}],
    }
    r = parse_flights(body, "cad")
    assert r.price_level == "low" and r.typical_low == 900 and len(r.itineraries) == 1
    it = r.itineraries[0]
    assert it.layovers[0].minutes == 510 and it.layovers[0].airport == "YYZ" and it.departure_token == "tok"
    hotels = parse_hotels({"properties": [{"name": "Moxy", "rate_per_night": {"extracted_lowest": 89},
                                           "gps_coordinates": {"latitude": 48.12, "longitude": 16.55}, "overall_rating": 4.3}]}, "cad")
    assert hotels[0].price == 89 and hotels[0].lat == 48.12


# --- Passport Index data --------------------------------------------------------
from app.visadata import VisaTable, parse_requirement  # noqa: E402

PI_CSV = """Passport,Destination,Requirement
UA,UA,-1
UA,IE,90
UA,DE,90
UA,GB,visa required
UA,US,visa required
UA,JP,visa required
UA,QA,visa on arrival
UA,MX,eta
UA,IN,e-visa
UA,ZZ,no admission
"""


def test_parse_requirement_values():
    assert parse_requirement("90").days == 90 and parse_requirement("90").kind == "free"
    assert parse_requirement("-1").kind == "home"
    assert parse_requirement("e-visa").kind == "evisa"
    assert parse_requirement("garbage") is None


@pytest.mark.parametrize("country,transit,status,kind", [
    ("IE", False, "ok", "free"),        # EU but not Schengen: visa-free for UA per the data
    ("QA", True, "ok", "arrival"),
    ("US", True, "ok", "visa_held"),    # the profile holds a US visa
    ("GB", True, "check", "required"),  # DATV exemption thanks to US/CA visa
    ("JP", True, "check", "required"),  # airside transit usually fine
    ("JP", False, "visa", "required"),
    ("IN", False, "check", "evisa"),
    ("MX", False, "check", "eta"),
    ("ZZ", False, "visa", "banned"),
])
def test_hints_from_passport_index(country, transit, status, kind):
    table = VisaTable.from_csv(PI_CSV)
    h = hint(country, "UA", ["CA", "US"], transit=transit, table=table)
    assert (h.status, h.kind) == (status, kind)


def test_us_transit_without_visa_uses_data():
    table = VisaTable.from_csv(PI_CSV)
    assert hint("US", "UA", [], transit=True, table=table).status == "visa"
    assert hint("DE", "UA", [], transit=False, table=table).note.endswith("90 дней")


def test_calendar_params_and_parse():
    from app.sources.google import CalendarQuery, calendar_params, parse_calendar
    p = calendar_params(CalendarQuery("YWG", "CUN", date(2027, 1, 1), date(2027, 3, 1), 7, "cad"))
    assert p["engine"] == "google_flights_calendar" and p["round_trip_days"] == "7" and p["type"] == "1" and p["currency"] == "CAD"
    assert calendar_params(CalendarQuery("YWG", "CUN", date(2027, 1, 1), date(2027, 1, 9), None))["type"] == "2"
    rows = parse_calendar({"prices": [{"outbound_date": "2027-01-06", "return_date": "2027-01-13", "price": 577, "low_price": True},
                                      {"outbound_date": "bad"}]})
    assert len(rows) == 1 and rows[0].price == 577 and rows[0].low and rows[0].inbound == date(2027, 1, 13)


def test_transitous_falls_back_to_same_weekday_when_timetable_missing():
    import asyncio
    from datetime import timezone
    from app.sources.transit import GroundRoute, TransitousRouter

    asked = []

    class Fake(TransitousRouter):
        async def _route(self, a, b, depart):
            asked.append(depart)
            if depart > datetime(2026, 12, 20, tzinfo=timezone.utc):
                return None  # no timetable published that far ahead
            return GroundRoute(60, 1, depart, depart + timedelta(minutes=60), ())

    r = Fake(None, None, now=lambda: datetime(2026, 12, 1, tzinfo=timezone.utc))
    want = datetime(2027, 1, 13, 15, 0, tzinfo=timezone.utc)
    got = asyncio.run(r.route((0, 0), (1, 1), want))
    assert got.typical and got.depart == want and got.minutes == 60
    assert asked[1].weekday() == want.weekday() and asked[1] < datetime(2026, 12, 9, tzinfo=timezone.utc)


def test_transitous_prefers_typical_day_over_a_days_long_wait():
    import asyncio
    from datetime import timezone
    from app.sources.transit import GroundRoute, TransitousRouter

    class Fake(TransitousRouter):
        async def _route(self, a, b, depart):
            if depart > datetime(2026, 12, 20, tzinfo=timezone.utc):
                late = depart + timedelta(hours=40)  # partial timetable: first service two days later
                return GroundRoute(250, 2, late, late + timedelta(minutes=250), ())
            return GroundRoute(160, 2, depart + timedelta(minutes=10), depart + timedelta(minutes=170), ())

    r = Fake(None, None, now=lambda: datetime(2026, 12, 1, tzinfo=timezone.utc))
    want = datetime(2027, 1, 16, 21, 0, tzinfo=timezone.utc)
    got = asyncio.run(r.route((0, 0), (1, 1), want))
    assert got.typical and got.arrive == want + timedelta(minutes=170)


def test_calendar_uses_one_main_airport_per_city():
    import asyncio
    from app.db import Database, Repository
    from app.places import Directory
    from app.trips import TripService
    d = Directory(cities=[{"code": "MIA", "name": "Miami", "country_code": "US"}, {"code": "YWG", "name": "Winnipeg", "country_code": "CA"}],
                  countries=[], airlines=[],
                  airports=[{"code": "MIA", "city_code": "MIA", "country_code": "US", "name": "Miami Intl", "coordinates": {"lat": 25.79, "lon": -80.29}},
                            {"code": "OPF", "city_code": "MIA", "country_code": "US", "name": "Opa-locka", "coordinates": {"lat": 25.91, "lon": -80.28}},
                            {"code": "YWG", "city_code": "YWG", "country_code": "CA", "name": "Winnipeg", "coordinates": {"lat": 49.91, "lon": -97.24}}],
                  route_counts={"MIA": 516, "OPF": 3, "YWG": 80})
    assert d.airports_of("MIA") == ["MIA", "OPF"] and d.main_airport("MIA") == "MIA"
    seen = []

    class Google:
        name = "fake"

        async def calendar(self, q):
            seen.append((q.origin, q.destination))
            return []

    svc = TripService(Google(), d, Repository(Database(":memory:")))
    asyncio.run(svc.calendar_offers("YWG", ["MIA"], date(2027, 1, 10), date(2027, 2, 10), [7], "cad"))
    assert seen == [("YWG", "MIA")]


def test_same_named_cities_rank_busier_first():
    from app.places import Directory
    d = Directory(cities=[{"code": "BLA", "name": "Barcelona", "country_code": "VE"},
                          {"code": "BCN", "name": "Barcelona", "country_code": "ES"}],
                  countries=[], airlines=[],
                  airports=[{"code": "BLA", "city_code": "BLA", "coordinates": {"lat": 10.1, "lon": -64.7}},
                            {"code": "BCN", "city_code": "BCN", "coordinates": {"lat": 41.3, "lon": 2.1}}],
                  route_counts={"BCN": 400, "BLA": 5})
    assert [c.code for c in d.search("barcel")] == ["BCN", "BLA"]


def test_search_finds_cities_by_russian_and_ukrainian_names():
    from app.places import Directory
    d = Directory(cities=[{"code": "IEG", "name": "Zielona Gora", "country_code": "PL", "has_flightable_airport": False},
                          {"code": "TRD", "name": "Trondheim", "country_code": "NO"}],
                  countries=[{"code": "PL", "name": "Poland"}, {"code": "NO", "name": "Norway"}], airlines=[], airports=[],
                  names={"ru": {"cities": {"IEG": "Зелёна-Гура", "TRD": "Тронхейм"}, "countries": {"PL": "Польша"}},
                         "uk": {"cities": {"IEG": "Зелена Гура", "TRD": "Тронгейм"}, "countries": {"PL": "Польща"}}})
    assert [c.code for c in d.search("зелена гура", airports_only=False)] == ["IEG"]  # ё and the hyphen don't matter
    assert [c.code for c in d.search("Тронг")] == ["TRD"] and [c.code for c in d.search("тронх")] == ["TRD"]
    assert [c.code for c in d.search("zielona góra", airports_only=False)] == ["IEG"]
    assert d.city_name("IEG", "uk") == "Зелена Гура" and d.city_name("TRD", "en") == "Trondheim"
    assert d.country_name("PL", "ru") == "Польша" and d.country_name("NO", "ru") == "Norway"


def test_crimea_is_ukraine():
    import json
    from pathlib import Path
    from app.places import Directory
    d = Directory(cities=[{"code": "SIP", "name": "Simferopol", "country_code": "KX"}],
                  countries=[{"code": "UA", "name": "Ukraine"}, {"code": "KX", "name": "Crimea"}], airlines=[],
                  airports=[{"code": "SIP", "city_code": "SIP", "country_code": "KX", "coordinates": {"lat": 45.05, "lon": 33.98}}])
    assert d.country_of("SIP") == "UA" and d.city("SIP").country_code == "UA" and "KX" not in dict(d.countries())
    # The map draws Crimea inside Ukraine's shape: a point near Simferopol must be inside UA, not RU.
    world = json.loads((Path(__file__).resolve().parent.parent / "app" / "static" / "world.json").read_text())
    from app.stats import map_xy
    x, y = map_xy(44.95, 34.10)

    def inside(path):
        for part in path.split("Z"):
            pts = [tuple(map(float, p.split(","))) for p in part.lstrip("M").split("L") if p]
            hit = False
            for i in range(len(pts)):
                (x1, y1), (x2, y2) = pts[i], pts[i - 1]
                if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                    hit = not hit
            if hit:
                return True
        return False

    assert inside(world["countries"]["UA"]["d"]) and not inside(world["countries"]["RU"]["d"])
