import asyncio
from datetime import datetime, timedelta, timezone

from app.db import Database, Repository
from app.sources.transit import GroundLeg, GroundRoute
from app.trips import TripService, stay_window
from tests.test_api import app_env, register  # noqa: F401  (fixture)

UTC = timezone.utc


def test_stay_counts_the_wait_after_noon_checkout():
    arrive, leave, checkout = (datetime(2027, 1, 10, 23, tzinfo=UTC), datetime(2027, 1, 11, 15, tzinfo=UTC),
                               datetime(2027, 1, 11, 12, tzinfo=UTC))
    assert stay_window(arrive, leave, checkout) == {"hours": 16.0, "after_checkout_minutes": 180}
    assert stay_window(arrive, datetime(2027, 1, 11, 9, tzinfo=UTC), checkout)["after_checkout_minutes"] == 0


class Router:
    """Buses every 30 minutes, 40 minutes long, from 05:00 to 23:00 UTC."""

    def __init__(self):
        self.asked = []

    async def route(self, a, b, depart):
        self.asked.append(depart)
        t = depart.replace(minute=0 if depart.minute == 0 else 30, second=0) if depart.minute <= 30 else \
            depart.replace(minute=0, second=0) + timedelta(hours=1)
        if t.hour < 5:
            t = t.replace(hour=5, minute=0)
        if t.hour >= 23:
            return None
        leg = GroundLeg("BUS", "5A", "Airport", "Hotel", t, t + timedelta(minutes=40))
        return GroundRoute(minutes=40, transfers=0, depart=t, arrive=t + timedelta(minutes=40), legs=(leg,))


def _svc(places):
    svc = TripService(None, places, Repository(Database(":memory:")))
    svc.router = Router()
    return svc


def test_way_back_arrives_three_hours_before_the_flight_and_notes_checkout(places):
    # VIE is Europe/Vienna (UTC+1 in January): land 21:30, next flight 17:00 the day after.
    v = asyncio.run(_svc(places).hotel_route("VIE", 48.2, 16.4, datetime(2027, 1, 10, 21, 30), datetime(2027, 1, 11, 17, 0)))
    assert v["be_at_airport"] == "14:00" and v["back_on_time"]
    assert v["leave_by"] <= "13:20" and v["checkout"] == "12:00"
    assert v["after_checkout_text"]  # leaving after noon: a wait after checkout
    assert v["there"]["depart"] >= "22:10"  # off the plane first


def test_early_flight_without_buses_falls_back_to_a_taxi(places):
    # Next flight 06:00 local: be at the airport by 03:00, before the first bus.
    v = asyncio.run(_svc(places).hotel_route("VIE", 48.2, 16.4, datetime(2027, 1, 10, 20, 0), datetime(2027, 1, 11, 6, 0)))
    assert not v["back_on_time"] and v["back"]["estimated"] and v["after_checkout_text"] == ""


def test_hotels_endpoint_checks_the_dates(app_env):
    from fastapi.testclient import TestClient
    with TestClient(app_env) as c:
        register(c, app_env, "a@example.com")
        r = c.get("/api/hotels/route", params={"airport": "VIE", "lat": 48.2, "lon": 16.4,
                                               "arrive": "2027-01-11T10:00", "depart": "2027-01-10T10:00"})
        assert r.status_code == 400
