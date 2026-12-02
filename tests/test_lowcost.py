import asyncio
import json
from datetime import date, datetime

import httpx
import pytest

from app.cache import ApiCache
from app.db import Database, Repository
from app.models import Offer
from app.sources import SourceError, SourceQuery
from app.sources.combined import CombinedSource
from app.sources.fx import FixedRates
from app.sources.lowcost import (RyanairSource, WizzSource, combine_round_trips, month_window, next_versions,
                                 parse_wizz_flights)

TODAY = lambda: date(2026, 12, 8)  # noqa: E731


@pytest.fixture(autouse=True)
def _no_wizz_gap(monkeypatch):
    monkeypatch.setattr("app.sources.lowcost.WIZZ_GAP", 0)


def _cache(tmp_path):
    return ApiCache(Repository(Database(tmp_path / "t.db")))


def _q(**kw):
    base = dict(origin="BTS", destination=None, month="2027-01", one_way=True, direct_only=False, currency="nok")
    return SourceQuery(**{**base, **kw})


def test_month_window_starts_today_and_skips_past_months():
    assert month_window("2026-12", date(2026, 12, 8)) == (date(2026, 12, 8), date(2026, 12, 31))
    assert month_window("2026-11", date(2026, 12, 8)) is None
    assert month_window("2027-01", date(2026, 12, 8), date(2027, 1, 12), date(2027, 2, 10)) == (date(2027, 1, 12), date(2027, 1, 31))
    assert month_window("2027-03", date(2026, 12, 8), date(2027, 1, 12), date(2027, 2, 10)) is None


def test_wizz_skips_days_without_a_price():
    flights = [{"departureDates": ["2027-01-03T08:45:00"], "price": {"amount": 739.0, "currencyCode": "NOK"}, "priceType": "price"},
               {"departureDates": ["2027-01-06T08:45:00"], "price": {"amount": 0.0, "currencyCode": "NOK"}, "priceType": "checkPrice"}]
    assert parse_wizz_flights(flights) == [(datetime(2027, 1, 3, 8, 45), 739.0, "NOK")]


def test_round_trips_pick_the_cheapest_way_back_within_nights():
    outs = [(datetime(2027, 1, 3), 300.0)]
    backs = [(datetime(2027, 1, 5), 100.0), (datetime(2027, 1, 8), 200.0), (datetime(2027, 1, 20), 50.0)]
    assert combine_round_trips(outs, backs, 3, 10) == [(outs[0], backs[1], 500.0)]


def test_next_versions_try_patch_then_minor_then_major():
    v = next_versions("29.27.0")
    assert v[:2] == ["29.27.1", "29.27.2"] and "29.28.0" in v and v[-1] == "30.2.0"


def test_ryanair_anywhere_round_trips_use_the_search_dates(tmp_path, places):
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/active"):
            return httpx.Response(200, json=[{"code": "BTS"}, {"code": "VIE"}])
        seen.append(dict(req.url.params))
        return httpx.Response(200, json={"fares": [
            {"outbound": {"departureAirport": {"iataCode": "BTS"}, "arrivalAirport": {"iataCode": "VIE"}, "flightNumber": "FR1",
                          "departureDate": "2027-01-20T07:00:00", "price": {"value": 1, "currencyCode": "NOK"}},
             "inbound": {"departureDate": "2027-01-25T20:00:00"}, "summary": {"price": {"value": 640.5, "currencyCode": "NOK"}}}]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            src = RyanairSource(client, _cache(tmp_path), places, FixedRates(), today=TODAY)
            return await src.fetch(_q(one_way=False, min_nights=3, max_nights=7,
                                      date_from=date(2027, 1, 12), date_to=date(2027, 2, 10)))

    got = asyncio.run(run())
    assert [(o.destination, o.price, o.airline, o.return_at.day) for o in got] == [("VIE", 640, "FR", 25)]
    # Ryanair returns one fare per destination, so it must be picked from the searched days only.
    assert seen[0]["outboundDepartureDateFrom"] == "2027-01-12" and seen[0]["outboundDepartureDateTo"] == "2027-01-31"
    assert "isReturn=true" in got[0].link


def test_ryanair_known_destination_gives_every_day_and_pairs_round_trips(tmp_path, places):
    calls = []

    def day(d, price):
        return {"day": d, "departureDate": d + "T07:00:00", "price": {"value": price, "currencyCode": "NOK"},
                "soldOut": False, "unavailable": False}

    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        calls.append(path)
        if path.endswith("/active"):
            return httpx.Response(200, json=[{"code": "BTS"}, {"code": "VIE"}])
        if path.endswith("/oneWayFares"):  # which destinations are flown in these dates
            return httpx.Response(200, json={"fares": [{"outbound": {
                "departureAirport": {"iataCode": "BTS"}, "arrivalAirport": {"iataCode": "VIE"},
                "departureDate": "2027-01-14T07:00:00", "price": {"value": 99, "currencyCode": "NOK"}}}]})
        if "/BTS/VIE/" in path:
            return httpx.Response(200, json={"outbound": {"fares": [day("2027-01-11", 50), day("2027-01-14", 99), day("2027-01-20", 120)]}})
        if "/VIE/BTS/" in path:
            return httpx.Response(200, json={"outbound": {"fares": [day("2027-01-18", 80), day("2027-01-24", 60)]}})
        raise AssertionError(path)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            src = RyanairSource(client, _cache(tmp_path), places, FixedRates(), today=TODAY)
            return await src.fetch(_q(destination="VIE", one_way=False, min_nights=3, max_nights=7,
                                      date_from=date(2027, 1, 12), date_to=date(2027, 1, 31)))

    got = sorted((o.depart_at.day, o.return_at.day, o.price) for o in asyncio.run(run()))
    # Jan 11 is before the search starts; Jan 14 pairs with Jan 18 (cheapest within 3..7 nights), Jan 20 with Jan 24.
    assert got == [(14, 18, 179), (20, 24, 180)]


def test_ryanair_skips_airports_it_doesnt_serve(tmp_path, places):
    def handler(req):
        if req.url.path.endswith("/active"):
            return httpx.Response(200, json=[{"code": "VIE"}])
        raise AssertionError("no fare request for an airport Ryanair doesn't fly from")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await RyanairSource(client, _cache(tmp_path), places, FixedRates(), today=TODAY).fetch(_q(origin="YWG"))

    assert asyncio.run(run()) == []


def test_wizz_finds_a_new_build_and_converts_currency(tmp_path, places):
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        version = req.url.path.split("/")[1]
        if version != "29.28.0":
            return httpx.Response(404)
        if req.url.path.endswith("/asset/map"):
            return httpx.Response(200, json={"cities": [{"iata": "BTS", "connections": [{"iata": "LHR"}]}]})
        body = json.loads(req.content)
        assert body["flightList"][0]["departureStation"] == "BTS"
        return httpx.Response(200, json={"outboundFlights": [
            {"departureDates": ["2027-01-12T09:00:00"], "price": {"amount": 100.0, "currencyCode": "EUR"}, "priceType": "price"}]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await WizzSource(client, _cache(tmp_path), places, FixedRates(), today=TODAY).fetch(_q())

    got = asyncio.run(run())
    # 100 EUR in NOK through the fallback table (6.9 / 0.64).
    assert [(o.destination, o.price, o.currency, o.airline) for o in got] == [("LON", 1078, "nok", "W6")]
    assert got[0].destination_airport == "LHR" and "/BTS/LHR/2027-01-12/null/" in got[0].link
    assert ("GET", "/29.28.0/Api/asset/map") in calls


class _Src:
    def __init__(self, name, result):
        self.name, self.result = name, result

    async def fetch(self, q):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _offer(dest):
    return Offer(origin="TRD", destination=dest, depart_at=datetime(2027, 1, 3), return_at=None, price=1, currency="nok")


def test_combined_pools_offers_and_survives_a_broken_extra():
    s = CombinedSource(_Src("tp", [_offer("OSL")]), [_Src("fr", SourceError("down")), _Src("w6", [_offer("GDN")])])
    assert [o.destination for o in asyncio.run(s.fetch(_q()))] == ["OSL", "GDN"] and s.name == "tp+fr+w6"


def test_combined_main_error_shows_only_when_nothing_found():
    s = CombinedSource(_Src("tp", SourceError("no token")), [_Src("w6", [])])
    with pytest.raises(SourceError):
        asyncio.run(s.fetch(_q()))
    s = CombinedSource(_Src("tp", SourceError("no token")), [_Src("w6", [_offer("GDN")])])
    assert len(asyncio.run(s.fetch(_q()))) == 1


def test_low_cost_times_carry_the_airport_zone_so_they_sort_with_other_sources(tmp_path, places):
    from app.filters import apply
    from app.models import SearchParams

    def handler(req):
        if req.url.path.endswith("/active"):
            return httpx.Response(200, json=[{"code": "BTS"}])
        return httpx.Response(200, json={"fares": [{"outbound": {
            "departureAirport": {"iataCode": "BTS"}, "arrivalAirport": {"iataCode": "VIE"},
            "departureDate": "2027-01-10T07:00:00", "price": {"value": 100, "currencyCode": "NOK"}}}]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await RyanairSource(client, _cache(tmp_path), places, FixedRates(), today=TODAY).fetch(_q())

    fr = asyncio.run(run())
    assert str(fr[0].depart_at.tzinfo) == "Europe/Bratislava"
    from datetime import timezone
    tp = Offer(origin="BTS", destination="LON", depart_at=datetime(2027, 1, 10, 9, tzinfo=timezone.utc), return_at=None,
               price=50, currency="nok")
    p = SearchParams(origins=["BTS"], trip_type="one_way", depart_from=date(2027, 1, 1), depart_to=date(2027, 1, 31))
    assert len(apply(fr + [tp], p, places)) == 2  # mixing both used to raise TypeError


def test_wizz_backs_off_after_503(tmp_path, places):
    calls = []

    def handler(req):
        calls.append(req.url.path)
        return httpx.Response(503)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            src = WizzSource(client, _cache(tmp_path), places, FixedRates(), today=TODAY)
            for _ in range(3):
                with pytest.raises(SourceError):
                    await src.routes()

    asyncio.run(run())
    assert len(calls) == 1  # after the first 503 it stops asking


def test_ryanair_is_asked_in_euros_for_currencies_it_does_not_sell_in(tmp_path, places):
    seen = []

    def handler(req):
        if req.url.path.endswith("/active"):
            return httpx.Response(200, json=[{"code": "BTS"}])
        seen.append(req.url.params["currency"])
        return httpx.Response(200, json={"fares": [{"outbound": {
            "departureAirport": {"iataCode": "BTS"}, "arrivalAirport": {"iataCode": "VIE"},
            "departureDate": "2027-01-10T07:00:00", "price": {"value": 100, "currencyCode": "EUR"}}}]})

    async def run(currency):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await RyanairSource(client, _cache(tmp_path), places, FixedRates(), today=TODAY).fetch(_q(currency=currency))

    got = asyncio.run(run("cad"))
    # Asked in CAD, Ryanair answers with every price empty; 100 EUR through the fallback table (1 / 0.64).
    assert seen == ["EUR"] and [(o.price, o.currency) for o in got] == [(156, "cad")]
    asyncio.run(run("nok"))
    assert seen[-1] == "NOK"
