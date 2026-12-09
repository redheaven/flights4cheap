"""End-to-end through the HTTP API with the demo source and no network."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def app_env(tmp_path, monkeypatch, places):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SECRETS_DIR", str(tmp_path / "no-secrets"))
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("PUBLIC_URL", "http://testserver")
    for var in ("TELEGRAM_BOT_TOKEN", "SMTP_HOST", "GOOGLE_CLIENT_ID", "GITHUB_CLIENT_ID", "DISCORD_CLIENT_ID"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr("app.config.SECRETS_DIR", tmp_path / "no-secrets")
    monkeypatch.setattr("app.main.load_directory", lambda _: places)
    from app.sources.demo import DemoSource
    monkeypatch.setattr("app.main.DemoSource", lambda: DemoSource(day=date(2026, 1, 1)))
    from app.visadata import VisaTable
    monkeypatch.setattr("app.main.load_visa_table", lambda _: VisaTable({}))  # no network in tests
    from app.main import app
    return app


def register(c, app, email, admin=False, password="correct horse battery"):
    code = app.state.store.create_invite(None, note="test", is_admin=admin)
    r = c.post("/api/auth/register", json={"invite": code, "email": email, "password": password, "name": email.split("@")[0]})
    assert r.status_code == 200, r.text
    return r


@pytest.fixture
def client(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "admin@example.com", admin=True)
        yield c


def window():
    start = date.today() + timedelta(days=10)
    return {"depart_from": str(start), "depart_to": str(start + timedelta(days=40))}


def test_assets_are_versioned_and_page_not_cached(client):
    page = client.get("/")
    assert page.headers["cache-control"] == "no-cache"
    import re
    v = re.search(r'/static/style\.css\?v=([0-9a-f]{12})"', page.text).group(1)
    assert f"/static/app.js?v={v}" in page.text and f'window.F4C_V = "{v}"' in page.text
    css = client.get(f"/static/style.css?v={v}")
    assert css.status_code == 200 and "immutable" in css.headers["cache-control"] and "Twemoji" in css.text


def test_search_returns_filtered_offers(client):
    r = client.post("/api/search?group=true", json={**window(), "countries": ["MX"], "max_stops": 1})
    assert r.status_code == 200
    offers = r.json()["offers"]
    assert offers and all(o["country_code"] == "MX" and o["stops"] <= 1 for o in offers)
    assert len({o["destination"] for o in offers}) == len(offers)


def test_invalid_params_are_rejected(client):
    r = client.post("/api/search", json={"depart_from": "2027-02-01", "depart_to": "2027-01-01"})
    assert r.status_code == 422


def test_too_broad_search_is_refused(client):
    dests = [f"A{i:02d}" for i in range(30)]
    r = client.post("/api/search", json={"depart_from": str(date.today()), "depart_to": str(date.today() + timedelta(days=200)),
                                          "destinations": dests})
    assert r.status_code == 400


def test_watch_lifecycle_and_report(client):
    w = client.post("/api/watches", json={"name": "Мексика", "params": {**window(), "countries": ["MX"]}}).json()
    assert client.get("/api/watches").json()[0]["name"] == "Мексика"
    assert client.post(f"/api/watches/{w['id']}/preview").json()["deals"]

    run = client.post("/api/reports/run").json()
    assert run["report_id"] and run["delivered"] == []
    assert "Cancun" in client.get(f"/reports/{run['report_id']}").text
    assert client.get(f"/api/watches/{w['id']}/history").json()[0]["destination"] == "CUN"

    assert client.delete(f"/api/watches/{w['id']}").status_code == 204
    assert client.get(f"/api/watches/{w['id']}").status_code == 404


def test_profile_roundtrip_and_hints(client):
    assert client.get("/api/profile").json()["passport"] == "UA"
    r = client.put("/api/profile", json={"passport": "ua", "visas": ["us"], "min_layover_minutes": 150})
    assert r.status_code == 200 and r.json()["visas"] == ["US"]
    hints = {h["code"]: h["status"] for h in client.get("/api/profile/hints").json()["hubs"]}
    assert hints["US"] == "ok" and hints["CA"] == "visa"


def test_check_flights_applies_layover_rule(client):
    start = date.today() + timedelta(days=30)
    r = client.post("/api/flights/check", json={"destinations": ["CUN"], "depart": str(start), "return_date": str(start + timedelta(days=7))})
    assert r.status_code == 200
    body = r.json()
    assert body["itineraries"] and body["profile"]["min_layover"] == "2 ч 00 мин"
    for it in body["itineraries"]:
        assert all(l["minutes"] >= 120 for l in it["layovers"])
    token = next(i["departure_token"] for i in body["itineraries"] if i["departure_token"])
    back = client.post("/api/flights/check", json={"destinations": ["CUN"], "depart": str(start),
                                                   "return_date": str(start + timedelta(days=7)), "departure_token": token}).json()
    assert back["itineraries"][0]["origin"] == "CUN"


def test_plan_door_to_door(client):
    start = date.today() + timedelta(days=30)
    r = client.post("/api/plan", json={"city": "BTS", "depart": str(start), "return_date": str(start + timedelta(days=10))}).json()
    codes = [o["airport"] for o in r["options"]]
    assert set(codes) >= {"BTS", "VIE", "BUD"}
    vie = next(o for o in r["options"] if o["airport"] == "VIE")
    assert vie["ground_cost_curated"] and vie["ground"]["legs"] and vie["door_minutes"] > 0
    assert vie["price"] == round(vie["flight"]["price"] + 2 * 15)  # curated VIE-BTS bus, both ways
    assert vie["changes"] == len(vie["flight"]["layovers"]) + 1 + vie["ground"]["transfers"]
    scores = [o["score"] for o in r["options"]]
    assert scores == sorted(scores) and r["options"][0].get("best")
    assert sum(1 for o in r["options"] if o.get("cheapest")) == 1 and sum(1 for o in r["options"] if o.get("fastest")) == 1
    # Any point on the map works too, e.g. a friend's address.
    p = client.post("/api/plan", json={"place": {"name": "Friend", "lat": 48.15, "lon": 17.11}, "depart": str(start)}).json()
    assert p["city"] == "Friend" and p["options"]
    assert client.post("/api/plan", json={"depart": str(start)}).status_code == 400


def test_hotels_and_dates(client):
    h = client.get(f"/api/hotels?airport=VIE&check_in={date.today() + timedelta(days=20)}").json()
    assert h["hotels"] and h["airport_name"] == "Vienna International Airport"
    assert client.post("/api/dates", json={**window()}).status_code == 422  # needs a destination
    d = client.post("/api/dates", json={**window(), "destinations": ["CUN"], "nights": [5, 7]}).json()
    assert d["source"] == "google" and set(d["calendar"]) == {"5", "7"}
    assert len(d["calendar"]["7"]) == 41  # a price for every day of the window
    assert len(d["depart_weekdays"]) == 7 and d["top"] and d["top"][0]["stops_text"] == ""
    too_many = client.post("/api/dates", json={**window(), "destinations": ["CUN", "LAS", "YVR"], "nights": [5, 7, 10, 12]})
    assert too_many.status_code == 422  # at most three trip lengths


def test_watch_verification_in_report(client):
    client.post("/api/watches", json={"name": "Проверка", "verify_top": 2, "params": {**window(), "countries": ["MX"]}})
    run = client.post("/api/reports/run").json()
    assert "Google Flights" in client.get(f"/reports/{run['report_id']}").text


def test_english_ui_and_report(client):
    r = client.post("/api/search", json={"depart_from": "2027-02-01", "depart_to": "2027-01-01"}, headers={"X-Lang": "en"})
    assert "Departure window ends before it starts" in r.text
    assert client.put("/api/profile", json={"lang": "en"}).json()["lang"] == "en"
    client.post("/api/watches", json={"name": "Mexico", "params": {**window(), "countries": ["MX"]}})
    run = client.post("/api/reports/run").json()
    html = client.get(f"/reports/{run['report_id']}").text
    assert "Cheap flights" in html and "Buy" in html


def test_tours_endpoint_and_tour_watch_report(client):
    start = date.today() + timedelta(days=10)
    body = {"depart_from": str(start), "depart_to": str(start + timedelta(days=80)), "destinations": ["CUN", "LAS", "YVR", "MCO"],
            "nights": 7, "nights_flex": 3, "adults": 2, "stars": [4, 5], "max_stops": None}
    r = client.post("/api/tours", json=body).json()
    assert r["packages"] and r["operators"]
    pp = [p["per_person"] for p in r["packages"]]
    assert pp == sorted(pp) and all(p["hotel_name"] for p in r["packages"])
    assert all(p["operator_links"] and p["operator_links"][0]["name"] == "WestJet Vacations" for p in r["packages"])
    assert all(p["hotel_stars"] in (4, 5) for p in r["packages"])
    assert all("class%3D4%3Bclass%3D5" in next(l["url"] for l in p["operator_links"] if l["name"] == "Booking.com") for p in r["packages"])
    client.post("/api/watches", json={"name": "Hot tours", "kind": "tours", "tour": body})
    run = client.post("/api/reports/run").json()
    html = client.get(f"/reports/{run['report_id']}").text
    assert "🏨" in html and "на человека" in html


def test_profile_entry_rules_and_report_passengers(client, app_env):
    from app.visadata import VisaTable
    app_env.state.visa_table = VisaTable.from_csv("Passport,Destination,Requirement\nUA,IE,90\nUA,JP,visa required\nUA,US,visa required\n", "2026-02-17")
    h = client.get("/api/profile/hints").json()
    by = {c["code"]: c for c in h["countries"]}
    assert by["IE"]["kind"] == "free" and by["US"]["kind"] == "visa_held" and h["summary"]["free"] == 1
    client.post("/api/watches", json={"name": "Family", "params": {**window(), "countries": ["MX"], "passengers": 3}})
    run = client.post("/api/reports/run").json()
    page = client.get(f"/reports/{run['report_id']}").text
    assert "👥 3" in page and "за 3" in page


def test_saved_routes_lifecycle(client):
    start = date.today() + timedelta(days=30)
    req = {"city": "BTS", "depart": str(start), "return_date": str(start + timedelta(days=10))}
    x = client.post("/api/plans/saved", json={"name": "Братислава", "request": req, "ui": {"radius": 400}}).json()
    assert x["result"]["options"] and x["best_price_text"] and not x["stale"] and not x["past"]
    lst = client.get("/api/plans/saved").json()
    assert [p["name"] for p in lst] == ["Братислава"] and "result" not in lst[0]
    assert client.get(f"/api/plans/saved/{x['id']}").json()["ui"] == {"radius": 400}
    r = client.post(f"/api/plans/saved/{x['id']}/refresh").json()
    assert r["refreshed_at"] >= x["refreshed_at"] and r["result"]["options"]
    assert client.delete(f"/api/plans/saved/{x['id']}").status_code == 204
    assert client.get(f"/api/plans/saved/{x['id']}").status_code == 404


def test_avatar_upload_is_checked_and_served(app_env):
    import base64
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    with TestClient(app_env) as c:
        register(c, app_env, "me@example.com")
        assert c.get("/api/auth/me").json()["user"]["avatar"] is None
        bad = "data:image/png;base64," + base64.b64encode(b"<svg onload=alert(1)>").decode()
        assert c.put("/api/account/avatar", json={"image": bad}).status_code == 400  # the bytes decide, not the label
        big = "data:image/png;base64," + base64.b64encode(png + b"\x00" * 400_000).decode()
        assert c.put("/api/account/avatar", json={"image": big}).status_code == 422
        v = c.put("/api/account/avatar", json={"image": "data:image/png;base64," + base64.b64encode(png).decode()}).json()["avatar"]
        assert c.get("/api/auth/me").json()["user"]["avatar"] == v
        r = c.get(f"/api/account/avatar?v={v}")
        assert r.content == png and r.headers["content-type"] == "image/png" and r.headers["x-content-type-options"] == "nosniff"
        assert c.delete("/api/account/avatar").status_code == 204 and c.get("/api/account/avatar").status_code == 404


def test_weekend_calendar_has_only_thursday_friday_departures(app_env):
    from datetime import date as d
    with TestClient(app_env) as c:
        register(c, app_env, "w@example.com")
        r = c.post("/api/dates", json={"origin": "YWG", "destinations": ["CUN"], "depart_from": "2027-02-01",
                                       "depart_to": "2027-03-15", "nights": [7], "weekends": True}).json()
        assert set(r["calendar"]) <= {"2", "3"} and r["cells"]
        for cell in r["cells"]:
            day = d.fromisoformat(cell["date"])
            assert day.weekday() in (3, 4) and (day.weekday() + cell["nights"]) % 7 in (6, 0)


def test_new_accounts_start_with_the_welcome_steps(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "new@example.com")
        me = c.get("/api/auth/me").json()
        assert me["profile"]["onboarded"] is False
        c.put("/api/profile", json={**me["profile"], "home": "TRD", "onboarded": True})
        assert c.get("/api/auth/me").json()["profile"]["onboarded"] is True
