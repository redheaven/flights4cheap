from datetime import date, datetime

from app import analysis
from app.models import PriceStats, SearchParams, Watch
from app.report import build
from app.service import WatchResult
from app.sources.travelpayouts import parse_row
from tests.conftest import make_offer


def test_drop_and_new_low_flags():
    d = analysis.to_deal(make_offer(price=400), PriceStats(previous=500, lowest=450, median=480, samples=5), 10)
    assert round(d.change_pct) == -20 and d.big_drop and d.new_low


def test_first_runs_are_not_new_lows():
    d = analysis.to_deal(make_offer(price=400), PriceStats(previous=500, lowest=500, samples=1), 10)
    assert not d.new_low and d.big_drop


def test_rank_keeps_flagged_beyond_top_n():
    cheap = [analysis.to_deal(make_offer(dest=f"C{i}", price=100 + i), PriceStats(), 10) for i in range(3)]
    hot = analysis.to_deal(make_offer(dest="HOT", price=999), PriceStats(previous=1500, lowest=1200, samples=3), 10)
    ranked = analysis.rank(cheap + [hot], top_n=2)
    assert [d.offer.destination for d in ranked] == ["C0", "C1", "HOT"]


def _watch(**kw):
    p = SearchParams(depart_from=date(2027, 1, 1), depart_to=date(2027, 2, 1))
    return Watch(id=1, name="Солнце <3", created_at=datetime(2026, 11, 1), params=p, **kw)


def test_report_renders_and_escapes(places):
    deal = analysis.to_deal(make_offer(price=420, airline="WS"), PriceStats(previous=500, lowest=480, samples=4), 10)
    r = build([WatchResult(watch=_watch(), deals=[deal], destinations=1)], places, datetime(2026, 11, 30, 8), "http://pi:8080")
    assert "Cancun" in r.html and "C$420" in r.html and "Солнце &lt;3" in r.html
    assert r.summary["flagged"] == 1 and r.summary["cheapest"]["city"] == "Cancun"
    text = "\n".join(r.telegram)
    assert "↓16%" in text and "🔥" in text and "Солнце &lt;3" in text and "http://pi:8080/#/reports" in text
    assert r.worth_sending


def test_quiet_watch_without_news_is_not_sent(places):
    deal = analysis.to_deal(make_offer(price=500), PriceStats(previous=500, lowest=450, samples=4), 10)
    r = build([WatchResult(watch=_watch(report_always=False), deals=[deal], destinations=1)], places, datetime.now())
    assert not r.worth_sending


def test_telegram_is_split_under_limit(places):
    deals = [analysis.to_deal(make_offer(dest="CUN", price=100 + i), PriceStats(), 10) for i in range(50)]
    results = [WatchResult(watch=_watch(top_n=50), deals=deals, destinations=50) for _ in range(4)]
    chunks = build(results, places, datetime.now()).telegram
    assert len(chunks) > 1 and all(len(c) <= 4096 for c in chunks)


def test_parse_travelpayouts_row():
    o = parse_row({
        "origin": "YWG", "destination": "CUN", "origin_airport": "YWG", "destination_airport": "CUN",
        "price": 512, "airline": "WS", "flight_number": 2654, "departure_at": "2027-01-10T07:15:00-06:00",
        "return_at": "2027-01-17T12:00:00-05:00", "transfers": 1, "return_transfers": 0,
        "duration_to": 330, "duration_back": 300, "link": "/search/YWG1001CUN17011?t=abc",
    }, "cad")
    assert o.price == 512 and o.stops == 1 and o.nights == 7 and o.flight_number == "2654"
    assert o.link == "https://www.aviasales.com/search/YWG1001CUN17011?t=abc"


def test_report_adds_reader_currency_next_to_foreign_prices(places):
    deal = analysis.to_deal(make_offer(price=500), PriceStats(), 10)
    r = build([WatchResult(watch=_watch(), deals=[deal], destinations=1)], places, datetime.now(),
              alt=("nok", {"cad": 6.88}))
    assert "C$500</b> · ≈ 3 440 kr" in "\n".join(r.telegram) and "≈ 3 440 kr" in r.html
    assert r.summary["cheapest"]["alt_text"] == "≈ 3 440 kr"
    same = build([WatchResult(watch=_watch(), deals=[deal], destinations=1)], places, datetime.now(), alt=("cad", {}))
    assert "≈" not in "\n".join(same.telegram)
