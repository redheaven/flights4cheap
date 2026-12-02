import asyncio
from datetime import date, datetime
from urllib.parse import parse_qs, urlparse

import httpx

from app.cache import ApiCache
from app.db import Database, Repository
from app.models import Hotel, Offer
from app.operator_links import operator_links, sunwing_days
from app.sources.sunwing import SunwingDestinations, parse_destinations
from app.tours import Package, TourService

# Trimmed from their answer for departures from Winnipeg.
BODY = {"Regions": [
    {"Name": "South", "DestinationGroups": [
        {"Name": "Mexico", "Destinations": [
            {"Name": "Cancun", "Code": "CUNCU", "ProviderCode": "2_3049111_24"},
            {"Name": "Riviera Maya", "Code": "CUNRM", "ProviderCode": "24"},
            {"Name": "Isla Mujeres", "Code": "CUNIM", "ProviderCode": "2478"},
            {"Name": "Puerto Vallarta", "Code": "PVRPV", "ProviderCode": "9_9_156"}]},
        {"Name": "Dominican Republic", "Destinations": [
            {"Name": "Punta Cana", "Code": "PUJPU", "ProviderCode": "10_710451"},
            {"Name": "Miches", "Code": "PUJMI", "ProviderCode": "710451"}]}]}]}


def test_resort_areas_are_merged_per_airport():
    assert parse_destinations(BODY) == {"CUN": "2_3049111_24_2478", "PVR": "9_156", "PUJ": "10_710451"}


def test_link_has_the_fields_their_results_page_takes():
    links = operator_links("YWG", "CUN", "Cancun", date(2027, 1, 15), 7, 2, sunwing=("YWG", "2_3049111_24"))
    assert links[0].name == "Sunwing" and links[0].precise
    q = {k: v[0] for k, v in parse_qs(urlparse(links[0].url).query).items()}
    assert urlparse(links[0].url).path == "/cgi-bin/resultspackage-plus.cgi"
    assert q == {"gateway_dep": "YWG", "dest_dep": "2_3049111_24", "date_dep": "20270115", "duration": "7DAYS",
                 "nb_adult": "2", "nb_rooms": "1", "nb_child": "0", "language": "en", "code_ag": "rds", "alias": "btd",
                 "engine": "S", "searchtype": "PA"}
    assert all(l.name != "Sunwing" for l in operator_links("YWG", "CUN", "Cancun", date(2027, 1, 15), 7, 2))


def test_tour_cards_link_to_sunwing_only_where_it_flies(tmp_path, places):
    calls = []

    def handler(req):
        calls.append(req.url.params["dep"])
        return httpx.Response(200, json=BODY)

    def pkg(dest):
        o = Offer(origin="YWG", destination=dest, depart_at=datetime(2027, 1, 15, 9), return_at=datetime(2027, 1, 22, 15),
                  price=500, currency="cad", origin_airport="YWG", destination_airport=dest)
        return Package(offer=o, hotel=Hotel(name="Resort", price=100, currency="cad"), nights=7, adults=2)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            t = TourService(None, None, places)
            t.sunwing = SunwingDestinations(client, ApiCache(Repository(Database(tmp_path / "t.db"))))
            await t._load_sunwing({"YWG"})
            await t._load_sunwing({"YWG"})  # second search: already known
            return t.view(pkg("CUN")), t.view(pkg("LAS"))

    cun, las = asyncio.run(run())
    assert cun["operator_links"][0]["name"] == "Sunwing" and "dest_dep=2_3049111_24_2478" in cun["operator_links"][0]["url"]
    assert all(l["name"] != "Sunwing" for l in las["operator_links"]) and calls == ["YWG"]


def test_sunwing_down_means_no_link_not_an_error(tmp_path):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))) as client:
            return await SunwingDestinations(client, ApiCache(Repository(Database(tmp_path / "t.db")))).ids("YWG")

    assert asyncio.run(run()) == {}


def test_length_is_rounded_to_one_sunwing_sells():
    assert [sunwing_days(n) for n in (2, 6, 7, 8, 9, 12, 30)] == [3, 5, 7, 7, 10, 10, 21]
    link = operator_links("YWG", "CUN", "Cancun", date(2027, 2, 18), 8, 1, sunwing=("YWG", "2"))[0]
    assert "duration=7DAYS" in link.url and "7" in link.note
