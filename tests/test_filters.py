from datetime import date

import pytest
from pydantic import ValidationError

from app import filters
from app.models import SearchParams
from tests.conftest import make_offer


def params(**kw):
    base = dict(depart_from=date(2027, 1, 1), depart_to=date(2027, 2, 28), min_nights=3, max_nights=10)
    return SearchParams(**{**base, **kw})


def test_months_between_spans_year_end():
    assert filters.months_between(date(2026, 11, 20), date(2027, 2, 1)) == ["2026-11", "2026-12", "2027-01", "2027-02"]


def test_round_trip_nights_window(places):
    assert filters.matches(make_offer(), params(), places)
    assert not filters.matches(make_offer(ret="2027-01-11T10:00"), params(), places)  # 1 night
    assert not filters.matches(make_offer(ret=None), params(), places)


def test_one_way_rejects_round_trips(places):
    p = params(trip_type="one_way")
    assert filters.matches(make_offer(ret=None), p, places)
    assert not filters.matches(make_offer(), p, places)


def test_departure_window_and_weekdays(places):
    assert not filters.matches(make_offer(depart="2027-03-05T08:00", ret="2027-03-10T08:00"), params(), places)
    sunday = make_offer(depart="2027-01-10T08:00")  # 2027-01-10 is a Sunday
    assert filters.matches(sunday, params(depart_weekdays=[6]), places)
    assert not filters.matches(sunday, params(depart_weekdays=[4, 5]), places)


def test_stops_price_duration_airlines(places):
    o = make_offer(stops=1, return_stops=2, price=700, duration_minutes=400, airline="WS")
    assert not filters.matches(o, params(max_stops=1), places)
    assert filters.matches(o, params(max_stops=2), places)
    assert not filters.matches(o, params(max_price=650), places)
    assert not filters.matches(o, params(max_duration_hours=6), places)
    assert not filters.matches(o, params(airlines_include=["AC"]), places)
    assert not filters.matches(o, params(airlines_exclude=["ws"]), places)


def test_country_filters_use_directory(places):
    assert filters.matches(make_offer(dest="CUN"), params(countries=["mx"]), places)
    assert not filters.matches(make_offer(dest="LAS"), params(countries=["MX"]), places)
    assert not filters.matches(make_offer(dest="LAS"), params(exclude_countries=["US"]), places)
    assert not filters.matches(make_offer(dest="CUN"), params(exclude_destinations=["CUN"]), places)


def test_apply_dedupes_and_sorts(places):
    a, b = make_offer(price=600), make_offer(dest="LAS", price=300)
    assert filters.apply([a, b, a], params(), places) == [b, a]


def test_cheapest_per_destination():
    offers = [make_offer(price=600), make_offer(price=450, depart="2027-01-12T08:00"), make_offer(dest="LAS", price=500)]
    best = filters.cheapest_per_destination(offers)
    assert [(o.destination, o.price) for o in best] == [("CUN", 450), ("LAS", 500)]


def test_params_validation():
    with pytest.raises(ValidationError):
        params(depart_to=date(2026, 12, 1))
    with pytest.raises(ValidationError):
        params(min_nights=10, max_nights=3)
    with pytest.raises(ValidationError):
        params(depart_weekdays=[7])
