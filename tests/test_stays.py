import asyncio
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.models import Hotel, SavedStayIn, StaySearchIn
from app.sources.google import HotelQuery, SitePrice, hotel_params, parse_hotels, parse_site_prices
from app.stays import StayService, saved_view, search_links, site_name
from tests.test_api import app_env, register  # noqa: F401  (fixture)

CHECK_IN = date.today() + timedelta(days=60)


def _q(**kw) -> StaySearchIn:
    return StaySearchIn(**{"city": "Lisbon", "check_in": CHECK_IN, "check_out": CHECK_IN + timedelta(days=3), **kw})


def test_site_prices_keep_each_sites_cheapest_offer_cheapest_first():
    body = {
        "featured_prices": [{"source": "Expedia", "link": "https://expedia.ca/x", "total_rate": {"extracted_lowest": 410}}],
        "prices": [
            {"source": "Booking.com", "link": "https://booking.com/a", "rate_per_night": {"extracted_lowest": 120},
             "total_rate": {"extracted_lowest": 360}},
            {"source": "Expedia", "link": "https://expedia.ca/y", "total_rate": {"extracted_lowest": 395}},
            {"link": "https://nameless.example"},
            {"source": "Hotel site", "official": True, "rate_per_night": {"extracted_lowest": 150}},
        ],
    }
    got = parse_site_prices(body, nights=3)
    assert [(p.source, p.total) for p in got] == [("Booking.com", 360), ("Expedia", 395), ("Hotel site", None)]
    assert got[1].link == "https://expedia.ca/y" and got[2].official
    # 150 a night is cheaper than 360 in total only for a one-night stay.
    assert parse_site_prices(body, nights=1)[0].source == "Hotel site"


def test_rentals_switch_google_to_vacation_rentals():
    q = HotelQuery(near="Lisbon", check_in=CHECK_IN, check_out=CHECK_IN + timedelta(days=2))
    assert "vacation_rentals" not in hotel_params(q)
    assert hotel_params(HotelQuery(**{**q.__dict__, "rentals": True}))["vacation_rentals"] == "true"


def test_hotels_keep_the_property_token_for_site_prices():
    body = {"properties": [{"name": "Loft", "type": "vacation rental", "property_token": "ChAbc",
                            "rate_per_night": {"extracted_lowest": 90}}]}
    h = parse_hotels(body, "cad")[0]
    assert (h.token, h.kind, h.price) == ("ChAbc", "vacation rental", 90)


@pytest.mark.parametrize("url,name", [
    ("https://www.booking.com/hotel/pt/x.html", "Booking.com"),
    ("https://www.expedia.ca/h123", "Expedia"),
    ("https://www.airbnb.ca/rooms/1", "Airbnb"),
    ("https://www.whitehouselisbon.com/en", "whitehouselisbon.com"),
    ("", "Google Hotels"),
])
def test_site_name(url, name):
    assert site_name(url) == name


def test_search_links_carry_city_dates_and_guests():
    links = {l["name"]: l["url"] for l in search_links(_q(city="San José", adults=3))}
    assert set(links) == {"Airbnb", "Booking.com", "Expedia", "Vrbo"}
    bnb = urlparse(links["Airbnb"])
    assert bnb.path == "/s/San%20Jos%C3%A9/homes"
    assert parse_qs(bnb.query) == {"checkin": [CHECK_IN.isoformat()], "checkout": [(CHECK_IN + timedelta(days=3)).isoformat()],
                                   "adults": ["3"]}
    assert parse_qs(urlparse(links["Booking.com"]).query)["ss"] == ["San José"]


def test_dates_are_checked():
    with pytest.raises(ValidationError):
        _q(check_out=CHECK_IN)
    with pytest.raises(ValidationError):
        _q(check_out=CHECK_IN + timedelta(days=31))


def test_saved_links_must_be_web_addresses():
    base = {"city": "Lisbon", "check_in": CHECK_IN, "check_out": CHECK_IN + timedelta(days=2), "name": "Flat"}
    with pytest.raises(ValidationError):
        SavedStayIn(**base, url="javascript:alert(1)")
    with pytest.raises(ValidationError):
        SavedStayIn(**base, thumbnail="data:image/png;base64,AAAA")
    assert SavedStayIn(**base, url=" https://www.airbnb.com/rooms/1 ").url == "https://www.airbnb.com/rooms/1"


class Google:
    def __init__(self):
        self.asked: list[HotelQuery] = []

    async def hotels(self, q):
        self.asked.append(q)
        return [Hotel(name="Dear", price=150, currency=q.currency, link="https://www.expedia.ca/h", token="t1"),
                Hotel(name="Cheap total", price=None, total=200, currency=q.currency),
                Hotel(name="No price", price=None, currency=q.currency)]

    async def hotel_prices(self, q, token):
        return [SitePrice(source="Vrbo", link="https://vrbo.com/1", nightly=80, total=None)]


def test_search_sorts_by_total_and_labels_the_source():
    g = Google()
    r = asyncio.run(StayService(g).search(_q(rentals=True, currency="eur")))
    assert g.asked[0].rentals and g.asked[0].near == "Lisbon"
    assert [(s["name"], s["total"]) for s in r["stays"]] == [("Cheap total", 200), ("Dear", 450), ("No price", None)]
    assert r["stays"][1]["source"] == "Expedia" and r["nights"] == 3 and len(r["links"]) == 4


def test_site_price_without_total_is_nightly_times_nights():
    p = asyncio.run(StayService(Google()).prices(_q(), "t1"))["prices"][0]
    assert (p["source"], p["total"]) == ("Vrbo", 240)


def test_saved_view_counts_nights_and_names_the_site():
    v = saved_view({"check_in": "2027-03-12", "check_out": "2027-03-15", "url": "https://www.airbnb.com/rooms/1",
                    "source": "", "total": 300, "currency": "eur"})
    assert v["nights"] == 3 and v["source"] == "Airbnb" and v["total_text"]


def test_saved_stays_belong_to_their_owner(app_env):
    body = {"city": "Lisbon", "check_in": CHECK_IN.isoformat(), "check_out": (CHECK_IN + timedelta(days=3)).isoformat(),
            "adults": 2, "name": "Alfama loft", "url": "https://www.airbnb.com/rooms/42", "total": 420, "source": "Airbnb"}
    with TestClient(app_env) as c:
        register(c, app_env, "a@example.com", admin=True)
        r = c.post("/api/stays/saved", json=body)
        assert r.status_code == 201, r.text
        sid = r.json()["id"]
        assert r.json()["nights"] == 3
        assert c.post("/api/stays/saved", json={**body, "url": "javascript:alert(1)"}).status_code == 422
        c.post("/api/auth/logout")
        register(c, app_env, "b@example.com")
        assert c.get("/api/stays/saved").json() == []
        assert c.delete(f"/api/stays/saved/{sid}").status_code == 404


def test_search_and_site_prices_in_demo_mode(app_env):
    q = {"city": "Lisbon", "check_in": CHECK_IN.isoformat(), "check_out": (CHECK_IN + timedelta(days=2)).isoformat(), "rentals": True}
    with TestClient(app_env) as c:
        register(c, app_env, "a@example.com", admin=True)
        r = c.post("/api/stays/search", json=q)
        assert r.status_code == 200, r.text
        stay = r.json()["stays"][0]
        assert stay["kind"] == "vacation rental" and stay["token"]
        p = c.post("/api/stays/prices", json={**q, "token": stay["token"]})
        assert p.status_code == 200 and p.json()["prices"]
        assert c.post("/api/stays/prices", json={**q, "token": "../etc"}).status_code == 422
        assert c.post("/api/stays/search", json={**q, "check_out": q["check_in"]}).status_code == 422
