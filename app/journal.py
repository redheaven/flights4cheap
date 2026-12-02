"""Application service: turn a finished saved route into a taken trip (or not), and build the stats page."""
from __future__ import annotations

from app.db import Repository
from app.i18n import get_lang
from app.places import Places
from app.stats import find_option, group_places, summarize, trip_from_option


def record_outcome(repo: Repository, places: Places, plan: dict, taken: bool, airport: str | None = None) -> int | None:
    """Store the answer to "did you go?"; returns the new trip id when they did."""
    repo.set_plan_outcome(plan["id"], plan["user_id"], "taken" if taken else "skipped")
    if not taken:
        return None
    chosen = plan.get("chosen") or {}
    option = find_option(plan["result"], airport or chosen.get("airport")) or chosen.get("option") or find_option(plan["result"], None)
    if not option:
        return None
    req = plan["request"]
    data = trip_from_option(option, plan["result"], bool(req.get("return_date")), places)
    return repo.add_trip(plan["user_id"], plan["id"], plan["name"], req["depart"], req.get("return_date"), data)


def stats_for(repo: Repository, places: Places, user_id: int) -> dict:
    profile = repo.get_profile(user_id)
    trips = repo.list_trips(user_id)
    home = places.country_of(profile.home)
    lang = get_lang()
    cities = [{**c, "name": places.city_name(c["code"], lang)} for c in repo.visited_cities(user_id)]
    out = summarize(trips, repo.visited(user_id), home, cities)
    out["trips_list"] = trips
    out["manual"] = sorted(repo.visited(user_id))
    trip_countries = {c for t in trips for c in t.get("countries", [])}
    out["places"] = group_places(set(out["manual"]), cities, trip_countries, lambda cc: places.country_name(cc, lang))
    return out
