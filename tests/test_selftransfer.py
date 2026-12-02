import asyncio
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from app.filters import apply
from app.models import Leg, SearchParams
from app.presenter import offer_view
from app.sources import SourceQuery
from app.sources.fx import FixedRates
from app.sources.lowcost import RyanairSource
from app.sources.selftransfer import SelfTransferSource, connect, pick_hubs
from tests.test_lowcost import TODAY, _cache

CET = ZoneInfo("Europe/Vienna")


def leg(a, b, day, hour, price, airline="FR", hours=1):
    d = datetime(2027, 1, day, hour, tzinfo=CET)
    return Leg(a, b, d, d + timedelta(hours=hours), airline, price, f"https://example/{a}{b}{day}")


class FakeAirline:
    """Flies the given legs; every route listed is flown both ways."""

    def __init__(self, airline, legs):
        self.airline, self.legs, self.asked = airline, legs, []

    async def neighbours(self, airports, start, end, currency):
        out = {}
        for x in self.legs:
            out.setdefault(x.origin_airport, set()).add(x.destination_airport)
            out.setdefault(x.destination_airport, set()).add(x.origin_airport)
        return {a: out[a] for a in airports if a in out}

    async def flights(self, a, b, out, back, currency):
        self.asked.append((a, b))
        pick = lambda x, y, r: [l for l in self.legs if (l.origin_airport, l.destination_airport) == (x, y)  # noqa: E731
                                and r and r[0] <= l.depart_at.date() <= r[1]]
        return pick(a, b, out), pick(b, a, back)


def _q(**kw):
    base = dict(origin="BTS", destination="BUD", month="2027-01", one_way=True, direct_only=False, currency="eur")
    return SourceQuery(**{**base, **kw})


def test_connect_needs_time_to_recheck_bags_and_takes_the_cheapest_onward_flight():
    first = leg("BTS", "VIE", 10, 7, 20)
    seconds = [leg("VIE", "BUD", 10, 9, 5),    # 1 h after landing: too tight for a self-transfer
               leg("VIE", "BUD", 10, 13, 40),
               leg("VIE", "BUD", 10, 18, 30),
               leg("VIE", "BUD", 12, 9, 1)]    # two days later: too long
    assert connect([first], seconds) == [(first, seconds[2])]


def test_hubs_are_shared_airports_other_than_the_ends_nearest_first(places):
    assert pick_hubs(places, ["BTS"], ["BUD"], {"VIE", "LHR", "BUD"}, {"VIE", "LHR", "BTS"}) == ["VIE", "LHR"]


def test_one_way_through_a_hub_mixing_airlines(places):
    fr = FakeAirline("FR", [leg("BTS", "VIE", 10, 7, 20)])
    w6 = FakeAirline("W6", [leg("VIE", "BUD", 10, 14, 15, "W6")])
    got = asyncio.run(SelfTransferSource([fr, w6], places, today=TODAY).fetch(_q()))
    assert len(got) == 1
    o = got[0]
    assert (o.origin, o.destination, o.price, o.stops, o.source) == ("BTS", "BUD", 35, 1, "selftransfer")
    assert [x.airline for x in o.legs] == ["FR", "W6"] and o.duration_minutes == 8 * 60
    assert o.airlines == {"FR", "W6"}


def test_round_trip_pairs_a_direct_flight_with_a_connection_back(places):
    fr = FakeAirline("FR", [leg("BTS", "BUD", 10, 8, 30), leg("BUD", "VIE", 14, 8, 10), leg("VIE", "BTS", 14, 15, 10)])
    got = asyncio.run(SelfTransferSource([fr], places, today=TODAY).fetch(
        _q(one_way=False, min_nights=3, max_nights=7)))
    assert [(o.price, o.stops, o.return_stops, len(o.legs)) for o in got] == [(50, 0, 1, 3)]


def test_direct_both_ways_and_anywhere_searches_are_left_to_the_airline_sources(places):
    fr = FakeAirline("FR", [leg("BTS", "BUD", 10, 8, 30), leg("BUD", "BTS", 14, 8, 30),
                            leg("BTS", "VIE", 10, 8, 1), leg("BUD", "VIE", 25, 8, 1)])
    src = SelfTransferSource([fr], places, today=TODAY)
    assert asyncio.run(src.fetch(_q(destination=None))) == [] and fr.asked == []
    assert asyncio.run(src.fetch(_q(one_way=False, min_nights=3, max_nights=7))) == [] and fr.asked


def test_card_shows_each_ticket_and_the_hub(places):
    fr = FakeAirline("FR", [leg("BTS", "VIE", 10, 7, 20)])
    w6 = FakeAirline("W6", [leg("VIE", "BUD", 10, 14, 15, "W6")])
    o = asyncio.run(SelfTransferSource([fr, w6], places, today=TODAY).fetch(_q()))[0]
    v = offer_view(o, places)
    assert v["stops_text"] == "🔁 через Vienna, отдельные билеты"
    assert [x["route"] for x in v["legs"]] == ["BTS → VIE", "VIE → BUD"] and v["legs"][1]["link"].endswith("VIEBUD10")
    assert v["book_url"] == o.legs[0].link


def test_excluding_an_airline_drops_connections_that_use_it_on_any_leg(places):
    fr = FakeAirline("FR", [leg("BTS", "VIE", 10, 7, 20)])
    w6 = FakeAirline("W6", [leg("VIE", "BUD", 10, 14, 15, "W6")])
    offers = asyncio.run(SelfTransferSource([fr, w6], places, today=TODAY).fetch(_q()))
    base = dict(origins=["BTS"], destinations=["BUD"], trip_type="one_way", depart_from=date(2027, 1, 1), depart_to=date(2027, 1, 31))
    assert apply(offers, SearchParams(**base), places)
    assert apply(offers, SearchParams(**base, airlines_exclude=["W6"]), places) == []
    assert apply(offers, SearchParams(**base, max_stops=0), places) == []


def test_ryanair_legs_keep_the_published_arrival_time(tmp_path, places):
    def handler(req):
        if req.url.path.endswith("/active"):
            return httpx.Response(200, json=[{"code": "BTS"}, {"code": "VIE"}])
        return httpx.Response(200, json={"outbound": {"fares": [{
            "day": "2027-01-14", "departureDate": "2027-01-14T07:00:00", "arrivalDate": "2027-01-14T08:05:00",
            "price": {"value": 99, "currencyCode": "EUR"}, "soldOut": False, "unavailable": False}]}})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            src = RyanairSource(client, _cache(tmp_path), places, FixedRates(), today=TODAY)
            return await src.flights("BTS", "VIE", (date(2027, 1, 12), date(2027, 1, 31)), None, "eur")

    there, back = asyncio.run(run())
    assert back == [] and there[0].arrive_at.hour == 8 and there[0].arrive_at.minute == 5 and there[0].price == 99
