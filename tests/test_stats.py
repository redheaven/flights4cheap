"""Trips taken: distances, countries, the "did you go?" flow and the stats endpoint."""
import asyncio
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.stats import flag_to_iso, map_xy, summarize, trip_from_option
from tests.test_api import app_env, register  # noqa: F401  (fixtures)

OPTION = {
    "airport": "VIE", "airport_name": "Vienna", "own": False, "km": 41, "door_minutes": 1300, "price": 1100, "price_text": "C$1 100",
    "flight": {"segments": [{"from": "YWG", "to": "MSP", "airline": "Delta", "flight_number": "DL 1"},
                            {"from": "MSP", "to": "VIE", "airline": "Delta", "flight_number": "DL 2"}],
               "layovers": [{"airport": "MSP"}]},
    "ground": {"legs": [{"mode": "COACH"}]},
}


def test_flag_to_iso():
    assert flag_to_iso("🇸🇰") == "SK" and flag_to_iso("🌍") == "" and flag_to_iso("") == ""


def test_trip_from_option_counts_both_ways(places):
    t = trip_from_option(OPTION, {"city": "Bratislava", "flag": "🇸🇰"}, True, places)
    assert t["countries"] == ["AT", "SK"] and t["transit"] == ["US"]
    assert t["flights"] == 4 and t["minutes"] == 2600
    assert 2 * 7000 < t["flight_km"] < 2 * 9000  # YWG-MSP-VIE, there and back
    assert t["ground_km"] == round(41 * 1.25 * 2)


def test_summarize_marks_home_visited_and_transit():
    s = summarize([{"name": "A", "flight_km": 100, "ground_km": 10, "flights": 2, "minutes": 120, "countries": ["SK"], "transit": ["US", "SK"]}],
                  {"PL"}, "CA")
    assert s["countries"] == {"SK": "visited", "PL": "visited", "US": "transit", "CA": "home"}
    assert s["visited_count"] == 3 and s["total_km"] == 110 and s["hours"] == 2


def _past_saved_plan(app, c, chosen=None):
    """Save a route, then move its dates into the past as if the trip happened."""
    start = date.today() + timedelta(days=20)
    x = c.post("/api/plans/saved", json={"name": "Братислава", "request": {"city": "BTS", "depart": str(start),
                                                                       "return_date": str(start + timedelta(days=7))},
                                         **({"chosen_airport": chosen} if chosen else {})}).json()
    db = app.state.repo.db
    import json
    row = db.one("SELECT request FROM saved_plans WHERE id = ?", (x["id"],))
    req = json.loads(row["request"])
    req["depart"], req["return_date"] = "2026-01-10", "2026-01-17"
    db.run("UPDATE saved_plans SET request = ? WHERE id = ?", (json.dumps(req), x["id"]))
    return x


def test_save_variant_answer_and_stats(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "me@example.com")
        x = _past_saved_plan(app_env, c, chosen="VIE")
        assert x["chosen"]["airport"] == "VIE"
        assert c.post(f"/api/plans/saved/{x['id']}/refresh").json()["chosen"]["missing"] is False
        pending = c.get("/api/trips/pending").json()
        assert [p["id"] for p in pending] == [x["id"]]
        trip = c.post(f"/api/plans/saved/{x['id']}/outcome", json={"taken": True}).json()
        assert trip["trip_id"]
        assert c.get("/api/trips/pending").json() == []
        st = c.get("/api/stats").json()
        assert st["trips"] == 1 and st["flights"] >= 2 and st["countries"]["AT"] == "visited" and st["countries"]["SK"] == "visited"
        assert st["countries"]["CA"] == "home" and st["trips_list"][0]["airport"] == "VIE"
        st = c.put("/api/stats/countries/pl", json={"visited": True}).json()
        assert st["countries"]["PL"] == "visited" and st["manual"] == ["PL"]
        c.delete(f"/api/trips/{st['trips_list'][0]['id']}")
        assert c.get("/api/stats").json()["trips"] == 0


def test_skipped_trip_is_not_counted(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "me@example.com")
        x = _past_saved_plan(app_env, c)
        assert c.post(f"/api/plans/saved/{x['id']}/outcome", json={"taken": False}).json() == {"trip_id": None}
        assert c.get("/api/stats").json()["trips"] == 0 and c.get("/api/trips/pending").json() == []


def test_telegram_asks_once_and_records_answer(app_env):
    from app.telegram_bot import TelegramBot
    with TestClient(app_env) as c:
        register(c, app_env, "me@example.com")
        c.put("/api/profile", json={"telegram_chat_id": "555"})
        x = _past_saved_plan(app_env, c, chosen="VIE")
        bot = TelegramBot("t", None, app_env.state.store, app_env.state.repo, app_env.state.service.places)
        sent = []

        async def fake(method, **params):
            sent.append((method, params))
            return {}
        bot._call = fake
        assert asyncio.run(bot.ask_pending()) == 1
        assert asyncio.run(bot.ask_pending()) == 0  # only once
        buttons = sent[0][1]["reply_markup"]["inline_keyboard"][0]
        assert buttons[0]["callback_data"] == f"trip:{x['id']}:y"
        # Someone else's chat can't answer.
        asyncio.run(bot.handle({"callback_query": {"id": "1", "data": f"trip:{x['id']}:y", "message": {"chat": {"id": 999}, "message_id": 1}}}))
        assert c.get("/api/stats").json()["trips"] == 0
        asyncio.run(bot.handle({"callback_query": {"id": "2", "data": f"trip:{x['id']}:y", "message": {"chat": {"id": 555}, "message_id": 1}}}))
        assert c.get("/api/stats").json()["trips"] == 1


def test_world_map_asset_has_countries():
    import json
    from pathlib import Path
    w = json.loads((Path(__file__).resolve().parent.parent / "app" / "static" / "world.json").read_text())
    assert {"UA", "CA", "NO", "FR", "SK", "AT"} <= set(w["countries"]) and w["w"] == 1000


def test_map_xy_matches_world_map_frame():
    assert map_xy(0, 0) == (500.0, 243.4)  # centre of the 1000 x 486.7 map
    wx, wy = map_xy(49.9, -97.1)  # Winnipeg: west of centre, north of the equator
    ox, oy = map_xy(63.4, 10.4)  # Trondheim
    assert wx < 500 < ox and oy < wy < 243.4


def test_cities_mark_their_country():
    cities = [{"code": "IEG", "name": "Zielona Gora", "country_code": "PL", "lat": 51.9, "lon": 15.5}]
    s = summarize([], {"MX"}, "CA", cities)
    assert s["countries"] == {"MX": "visited", "PL": "visited", "CA": "home"} and s["visited_count"] == 3
    assert s["cities"][0]["xy"] == map_xy(51.9, 15.5)


def test_visited_cities_api(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "me@example.com")
        # Towns without an airport can be found too.
        assert [x["code"] for x in c.get("/api/cities?q=zielona").json()] == ["IEG"]
        assert "IEG" not in [x["code"] for x in c.get("/api/places?q=zielona").json()]
        st = c.put("/api/stats/cities/ieg").json()
        assert st["countries"]["PL"] == "visited" and st["manual"] == [] and st["cities"][0]["name"] == "Zielona Gora"
        assert c.put("/api/stats/cities/LHR").status_code == 404  # airport codes aren't cities
        assert st["places"] == [{"code": "PL", "name": "PL", "manual": False, "trips": False,
                                 "cities": [{"code": "IEG", "name": "Zielona Gora"}]}]
        st = c.delete("/api/stats/cities/IEG").json()
        assert st["cities"] == [] and "PL" not in st["countries"] and st["places"] == []
        # Unmarking a country drops the cities marked in it.
        c.put("/api/stats/cities/IEG")
        st = c.put("/api/stats/countries/PL", json={"visited": False}).json()
        assert st["cities"] == [] and st["places"] == []


def test_group_places_by_country():
    from app.stats import group_places
    cities = [{"code": "VIE", "name": "Vienna", "country_code": "AT"}, {"code": "GRZ", "name": "Graz", "country_code": "AT"}]
    g = group_places({"IT"}, cities, {"SK"}, {"AT": "Austria", "IT": "Italy", "SK": "Slovakia"}.get)
    assert [(x["code"], x["manual"], x["trips"], [c["name"] for c in x["cities"]]) for x in g] == [
        ("AT", False, False, ["Graz", "Vienna"]), ("IT", True, False, []), ("SK", False, True, [])]
