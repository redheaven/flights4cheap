import asyncio
import json
from datetime import date

from app.sources.demo_google import DemoGoogle
from app.sources.google import FlightQuery, flight_params


def q(**kw):
    return FlightQuery(origin="YWG", destinations=("LAX",), depart=date(2027, 1, 10), return_date=date(2027, 1, 17), **kw)


def test_open_jaw_is_a_multi_city_search():
    p = flight_params(q(return_from="SFO,OAK"))
    assert p["type"] == "3" and "departure_id" not in p and "return_date" not in p
    assert json.loads(p["multi_city_json"]) == [
        {"departure_id": "YWG", "arrival_id": "LAX", "date": "2027-01-10"},
        {"departure_id": "SFO,OAK", "arrival_id": "YWG", "date": "2027-01-17"}]


def test_plain_round_trip_is_unchanged():
    p = flight_params(q())
    assert p["type"] == "1" and p["return_date"] == "2027-01-17" and "multi_city_json" not in p


def test_way_back_starts_from_the_other_city():
    g = DemoGoogle()
    first = asyncio.run(g.flights(q(return_from="SFO")))
    token = next(i.departure_token for i in first.itineraries if i.departure_token)
    back = asyncio.run(g.flights(q(return_from="SFO"), token))
    assert {i.segments[0].from_code for i in back.itineraries} == {"SFO"}
    assert {i.segments[-1].to_code for i in back.itineraries} == {"YWG"}
