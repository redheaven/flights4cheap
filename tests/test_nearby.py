import asyncio
from datetime import date

from app import geo
from app.db import Database, Repository
from app.models import Offer
from app.places import Directory
from app.trips import TripService


def places():
    def c(code, name, cc, lat, lon):
        return {"code": code, "name": name, "country_code": cc, "coordinates": {"lat": lat, "lon": lon}}

    def a(code, cc, lat, lon, tz):
        return {"code": code, "city_code": code, "country_code": cc, "time_zone": tz, "name": code,
                "coordinates": {"lat": lat, "lon": lon}}
    return Directory(
        cities=[c("YXL", "Sioux Lookout", "CA", 50.11, -91.91), c("YWG", "Winnipeg", "CA", 49.9, -97.1), c("MSP", "Minneapolis", "US", 44.98, -93.26),
                c("FAR", "Fargo", "US", 46.88, -96.79), c("GFK", "Grand Forks", "US", 47.92, -97.03),
                c("YYC", "Calgary", "CA", 51.05, -114.07), c("LAX", "Los Angeles", "US", 34.05, -118.24)],
        countries=[{"code": "CA", "name": "Canada"}, {"code": "US", "name": "United States"}], airlines=[],
        airports=[a("YXL", "CA", 50.11, -91.9, "America/Winnipeg"), a("YWG", "CA", 49.91, -97.24, "America/Winnipeg"), a("MSP", "US", 44.88, -93.22, "America/Chicago"),
                  a("FAR", "US", 46.92, -96.82, "America/Chicago"), a("GFK", "US", 47.95, -97.18, "America/Chicago"),
                  a("YYC", "CA", 51.13, -114.01, "America/Edmonton"), a("LAX", "US", 33.94, -118.41, "America/Los_Angeles")],
        route_counts={"YXL": 36, "YWG": 80, "MSP": 300, "FAR": 25, "GFK": 4, "YYC": 200, "LAX": 400})


def test_busier_airports_within_a_drive_and_never_tiny_fields_or_far_ones():
    alts = geo.departure_alternatives(places(), "YWG")
    # GFK too small, Calgary 1200 km away, Sioux Lookout a smaller airport in the same country
    assert [o.airport.code for o in alts] == ["MSP", "FAR"]
    msp = alts[0]
    assert 700 < msp.km < 800 and 8 * 60 < msp.minutes < 10 * 60


def test_drive_cost_counts_both_ways_and_parking():
    assert geo.drive_cost_cad(700, 7) == round(700 * 2 * 0.15 + 15 * 8)
    assert geo.drive_cost_cad(700, None) == round(700 * 2 * 0.15)  # one way: dropped off, no parking


def test_nearby_compares_the_whole_trip_cost(tmp_path):
    prices = {"YWG": 600, "MSP": 300, "FAR": 560}

    class Flights:
        async def search(self, p):
            o = p.origins[0]
            return [Offer(origin=o, destination="LAX", depart_at=__import__("datetime").datetime(2027, 1, 10),
                          return_at=__import__("datetime").datetime(2027, 1, 17), price=prices[o], currency="cad")]

    svc = TripService(None, places(), Repository(Database(tmp_path / "t.db")))
    svc.flights = Flights()
    r = asyncio.run(svc.nearby("YWG", ["LAX"], date(2027, 1, 10), date(2027, 1, 17), adults=2))
    assert r["home"]["total"] == 1200
    by = {o["airport"]: o for o in r["options"]}
    # Two people: flights 600 from Minneapolis plus the drive and 8 days of parking still beat 1200 from home.
    assert by["MSP"]["total"] == 600 + by["MSP"]["ground"] and by["MSP"]["saving"] > 0
    assert by["FAR"]["saving"] < 0  # cheaper by 40 a seat isn't worth the drive
    assert r["options"][0]["airport"] == "MSP" and not r["google"]
