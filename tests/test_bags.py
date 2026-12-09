import asyncio
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.bags import with_bag_fees
from app.db import Database, Repository
from app.models import Leg, Offer, SearchParams
from app.service import FlightService
from app.sources.fx import FixedRates

CET = ZoneInfo("Europe/Vienna")


def offer(airline, price=100, ret=True, legs=()):
    return Offer(origin="BTS", destination="VIE", depart_at=datetime(2027, 1, 10, 7),
                 return_at=datetime(2027, 1, 14, 7) if ret else None, price=price, currency="eur", airline=airline, legs=legs)


def test_fee_is_added_per_flight_for_known_low_cost_airlines_only():
    got = asyncio.run(with_bag_fees([offer("FR"), offer("FR", ret=False), offer("LH")], "cabin", FixedRates(), "eur"))
    assert [(o.price, o.bag_fee) for o in got] == [(140, 40), (120, 20), (100, 0)]
    checked = asyncio.run(with_bag_fees([offer("W6")], "checked", FixedRates(), "eur"))[0]
    assert checked.price == 170 and checked.bag_fee == 70
    assert asyncio.run(with_bag_fees([offer("FR")], "none", FixedRates(), "eur"))[0].price == 100


def test_self_transfer_pays_for_the_bag_on_each_airline():
    d = datetime(2027, 1, 10, 7, tzinfo=CET)
    legs = (Leg("TRD", "GDN", d, d + timedelta(hours=2), "W6", 50), Leg("GDN", "KRK", d + timedelta(hours=6), d + timedelta(hours=7), "FR", 30))
    o = asyncio.run(with_bag_fees([offer("W6", price=80, ret=False, legs=legs)], "checked", FixedRates(), "eur"))[0]
    assert o.bag_fee == 35 + 35 and o.price == 150


def test_fees_in_another_currency_are_converted():
    o = asyncio.run(with_bag_fees([offer("FR", ret=False)], "cabin", FixedRates(), "cad"))[0]
    assert o.bag_fee == round(20 / 0.64)  # 20 EUR through the fallback table


def test_max_price_filter_sees_the_bag(places):
    class Source:
        name = "fake"

        async def fetch(self, q):
            return [Offer(origin="BTS", destination="VIE", depart_at=datetime(2027, 1, 10, 7), return_at=None,
                          price=90, currency="eur", airline="FR", destination_airport="VIE")]

    svc = FlightService(Source(), places, Repository(Database(":memory:")))
    base = dict(origins=["BTS"], destinations=["VIE"], trip_type="one_way", depart_from=date(2027, 1, 1),
                depart_to=date(2027, 1, 31), currency="eur", max_price=100)
    assert len(asyncio.run(svc.search(SearchParams(**base)))) == 1
    assert asyncio.run(svc.search(SearchParams(**base, bags="cabin"))) == []  # 90 + 20 is over 100
