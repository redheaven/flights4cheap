from datetime import date, timedelta

from app.models import Hotel, TourParams
from app.tours import Package, pick_hotel
from tests.conftest import make_offer


def h(name, price, stars, ai=False, total=None):
    return Hotel(name=name, price=price, currency="cad", stars=stars, total=total,
                 amenities=("All-inclusive",) if ai else ("Pool",))


def test_pick_hotel_prefers_all_inclusive_and_respects_stars():
    hotels = [h("Cheap 2*", 60, 2), h("Plain 4*", 120, 4), h("AI 4*", 210, 4, ai=True), h("AI 3*", 150, 3, ai=True)]
    assert pick_hotel(hotels, [4, 5], all_inclusive=True).name == "AI 4*"
    assert pick_hotel(hotels, [4], all_inclusive=False).name == "Plain 4*"
    assert pick_hotel(hotels, [3], all_inclusive=True).name == "AI 3*"  # exactly 3, not "3 and up"
    assert pick_hotel(hotels, [5], all_inclusive=True) is None
    assert pick_hotel(hotels, [], all_inclusive=False).name == "Cheap 2*"  # any


def test_package_price_per_person():
    pkg = Package(offer=make_offer(price=600), hotel=h("AI", 200, 4, ai=True, total=1400), nights=7, adults=2)
    assert pkg.hotel_total == 1400 and pkg.per_person == 600 + 700
    no_total = Package(offer=make_offer(price=600), hotel=h("AI", 200, 4, ai=True), nights=7, adults=2)
    assert no_total.hotel_total == 1400


def test_tour_params_to_search():
    tp = TourParams(destinations=["cun"], nights=7, nights_flex=1, adults=2,
                    depart_from=date.today() + timedelta(days=10), depart_to=date.today() + timedelta(days=40))
    s = tp.as_search()
    assert s.destinations == ["CUN"] and (s.min_nights, s.max_nights) == (6, 8) and s.passengers == 2


def test_operator_links_are_prefilled():
    from datetime import date
    from urllib.parse import parse_qs, urlparse
    from app.operator_links import operator_links
    links = {l.name: l for l in operator_links("YWG", "CUN", "Cancun", date(2027, 2, 3), 7, 2, hotel="Riu Palace", stars=(3, 5))}
    wj = parse_qs(urlparse(links["WestJet Vacations"].url).query)
    # The engine wants numeric destination ids we don't have, so all destinations from the gateway.
    assert wj["gateway_dep"] == ["YWG"] and wj["dest_dep"] == ["ALL"] and wj["date_dep"] == ["20270203"]
    assert wj["duration"] == ["7"] and wj["nb_adult"] == ["2"] and wj["occupancy"] == ["D"]
    assert wj["star"] == ["3"] and wj["star_max"] == ["5"]  # a range: their engine can't take "3 and 5"
    only4 = parse_qs(urlparse(operator_links("YWG", "CUN", "Cancun", date(2027, 2, 3), 7, 2, stars=(4,))[0].url).query)
    assert only4["star"] == ["4"] and only4["star_max"] == ["4.5"]
    assert wj["code_ag"] == ["wes"] and not links["WestJet Vacations"].precise and "Sunwing" not in links
    assert "/FlightHotel/2027-02-03/2027-02-10?" in links["Expedia"].url and "NumAdult=2" in links["Expedia"].url
    assert "HotelClass=30" in links["Expedia"].url  # Expedia only does "N stars and up"
    bk = parse_qs(urlparse(links["Booking.com"].url).query)
    assert bk["ss"] == ["Cancun"] and bk["nflt"] == ["class=3;class=5"] and bk["checkout"] == ["2027-02-10"]
    hotel = parse_qs(urlparse(links["Booking.com (Riu Palace)"].url).query)
    assert hotel["ss"] == ["Riu Palace, Cancun"] and "nflt" not in hotel


def test_legacy_min_stars_becomes_exact_list():
    old = TourParams.model_validate({"min_stars": 4, "destinations": ["CUN"]})
    assert old.stars == [4, 5]
    assert TourParams.model_validate({"stars": [5], "destinations": ["CUN"]}).stars == [5]
    assert TourParams.model_validate({"stars": [], "destinations": ["CUN"]}).stars == []
