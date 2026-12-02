from datetime import datetime

import pytest

from app.models import Offer
from app.places import Directory


@pytest.fixture
def places():
    return Directory(
        cities=[
            {"code": "YWG", "name": "Winnipeg", "country_code": "CA", "has_flightable_airport": True},
            {"code": "CUN", "name": "Cancun", "country_code": "MX", "has_flightable_airport": True},
            {"code": "LAS", "name": "Las Vegas", "country_code": "US", "has_flightable_airport": True},
            {"code": "LON", "name": "London", "country_code": "GB", "has_flightable_airport": True},
            {"code": "BTS", "name": "Bratislava", "country_code": "SK", "coordinates": {"lat": 48.148, "lon": 17.107}},
            {"code": "VIE", "name": "Vienna", "country_code": "AT", "coordinates": {"lat": 48.208, "lon": 16.373}},
            {"code": "BUD", "name": "Budapest", "country_code": "HU", "coordinates": {"lat": 47.498, "lon": 19.040}},
            {"code": "MSP", "name": "Minneapolis", "country_code": "US", "coordinates": {"lat": 44.98, "lon": -93.26}},
            {"code": "IEG", "name": "Zielona Gora", "country_code": "PL", "has_flightable_airport": False,
             "coordinates": {"lat": 51.935, "lon": 15.506}},
        ],
        countries=[{"code": "CA", "name": "Canada"}, {"code": "MX", "name": "Mexico"},
                   {"code": "US", "name": "United States"}, {"code": "GB", "name": "United Kingdom"},
                   {"code": "SK", "name": "Slovakia"}, {"code": "AT", "name": "Austria"}, {"code": "HU", "name": "Hungary"}],
        airlines=[{"code": "WS", "name": "WestJet"}, {"code": "AC", "name": "Air Canada"}],
        airports=[
            {"code": "LHR", "city_code": "LON", "country_code": "GB", "coordinates": {"lat": 51.47, "lon": -0.45}},
            {"code": "BTS", "city_code": "BTS", "time_zone": "Europe/Bratislava", "country_code": "SK", "name": "Bratislava Airport", "coordinates": {"lat": 48.170, "lon": 17.200}},
            {"code": "VIE", "city_code": "VIE", "time_zone": "Europe/Vienna", "country_code": "AT", "name": "Vienna International Airport", "coordinates": {"lat": 48.120, "lon": 16.564}},
            {"code": "BUD", "city_code": "BUD", "time_zone": "Europe/Budapest", "country_code": "HU", "name": "Budapest Airport", "coordinates": {"lat": 47.437, "lon": 19.256}},
            {"code": "MSP", "city_code": "MSP", "time_zone": "America/Chicago", "country_code": "US", "name": "Minneapolis-St Paul", "coordinates": {"lat": 44.88, "lon": -93.22}},
            {"code": "YWG", "city_code": "YWG", "time_zone": "America/Winnipeg", "country_code": "CA", "name": "Winnipeg", "coordinates": {"lat": 49.91, "lon": -97.24}},
        ],
        route_counts={"VIE": 600, "BUD": 200, "BTS": 36, "YWG": 80},
    )


def make_offer(dest="CUN", depart="2027-01-10T08:00", ret="2027-01-17T10:00", price=500.0, **kw):
    return Offer(
        origin=kw.pop("origin", "YWG"), destination=dest,
        depart_at=datetime.fromisoformat(depart),
        return_at=datetime.fromisoformat(ret) if ret else None,
        price=price, currency="cad", **kw,
    )
