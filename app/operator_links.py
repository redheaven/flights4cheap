"""Search links into tour operators' own sites, pre-filled with the package's dates, nights and travellers.

None of them has a public API; these are the same results-page URLs their sites link to themselves."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import urlencode

from app.i18n import tr

@dataclass(frozen=True)
class OperatorLink:
    name: str
    url: str
    precise: bool  # True when destination and dates are both pre-filled
    note: str = ""  # what the link fills in, when it differs from the package


def _softvoyage(base: str, agency: str, origin: str, dest: str, depart: date, nights: int, adults: int, lang: str,
                **extra) -> str:
    params = {"gateway_dep": origin, "dest_dep": dest, "date_dep": depart.strftime("%Y%m%d"), "duration": nights,
              "price_max": 999999, "searchtype": "PA", "code_ag": agency, "language": lang, "nb_rooms": 1,
              "nb_adult_forf": adults, "nb_adult": adults, "nb_child_forf": 0, "nb_child": 0, "alias": extra.pop("alias", agency),
              **extra}
    return f"{base}?{urlencode(params)}"


# Sunwing sells fixed lengths; for any other its results page is empty (8 days to Cancun: nothing at all).
SUNWING_DAYS = (3, 4, 5, 7, 10, 14, 21)


def sunwing_days(nights: int) -> int:
    """The nearest length Sunwing sells; a tie goes to the shorter trip."""
    return min(SUNWING_DAYS, key=lambda d: (abs(d - nights), d))


def sunwing_link(origin: str, dest_ids: str, depart: date, nights: int, adults: int, lang: str = "en") -> str:
    """Their results page opened as a plain link; the same fields their own "clear filters" form sends."""
    params = {"gateway_dep": origin, "dest_dep": dest_ids, "date_dep": depart.strftime("%Y%m%d"),
              "duration": f"{sunwing_days(nights)}DAYS", "nb_adult": adults, "nb_rooms": 1, "nb_child": 0, "language": lang,
              "code_ag": "rds", "alias": "btd", "engine": "S", "searchtype": "PA"}
    return f"https://book.sunwing.ca/cgi-bin/resultspackage-plus.cgi?{urlencode(params)}"


def operator_links(origin: str, dest_iata: str, city: str, depart: date, nights: int, adults: int,
                   hotel: str = "", lang: str = "en", stars: tuple[int, ...] = (),
                   sunwing: tuple[str, str] | None = None) -> list[OperatorLink]:
    """`sunwing`: (departure airport, Sunwing's ids for the destination); without it Sunwing isn't pre-filled."""
    site_lang = "fr" if lang == "fr" else "en"
    ret = depart + timedelta(days=nights)
    # The engine wants its own numeric destination ids, which aren't public, so search all destinations.
    # It takes a star range (star..star_max), not a list; .5 on the top keeps 4.5★ resorts in.
    star = {"star": min(stars), "star_max": max(stars) + (0.5 if max(stars) < 5 else 0)} if stars else {}
    links = [
        OperatorLink("WestJet Vacations", _softvoyage("https://vacationbookings.westjet.com/cgi-bin/handler.cgi", "wes", origin,
                                                      "ALL", depart, nights, adults, site_lang,
                                                      **({"occupancy": "D"} if adults == 2 else {}), **star), False),
        # Expedia only knows "N stars and up", so use the lowest wanted rating.
        OperatorLink("Expedia", f"https://www.expedia.ca/go/package/search/FlightHotel/{depart.isoformat()}/{ret.isoformat()}?"
                                + urlencode({"FromAirport": origin, "Destination": city, "NumRoom": 1, "NumAdult": adults,
                                             **({"HotelClass": min(stars) * 10} if stars else {})}), True),
    ]
    if sunwing:
        # Each resort has departures only on some weekdays; their page then offers the nearest ones.
        days = sunwing_days(nights)
        links.insert(0, OperatorLink("Sunwing", sunwing_link(*sunwing, depart, nights, adults, site_lang), True,
                                     note=tr("направление и {n} дн.; если в этот день вылета нет, Sunwing предложит ближайшие даты", n=days)))
    booking = {"checkin": depart.isoformat(), "checkout": ret.isoformat(), "group_adults": adults, "no_rooms": 1, "group_children": 0}
    if stars:
        booking["nflt"] = ";".join(f"class={s}" for s in stars)
    links.append(OperatorLink("Booking.com", "https://www.booking.com/searchresults.html?" + urlencode({"ss": city, **booking}), True))
    if hotel:
        links.append(OperatorLink("Booking.com (" + hotel + ")", "https://www.booking.com/searchresults.html?" + urlencode(
            {"ss": f"{hotel}, {city}", **{k: v for k, v in booking.items() if k != "nflt"}}), True))
    return links


# Home pages for browsing; Sunwing is also pre-filled per package when it flies there (see sunwing_link).
GENERIC = [
    ("Sunwing", "https://www.sunwing.ca/en/"),
    ("Air Canada Vacations", "https://vacations.aircanada.com/en/"),
    ("Air Transat", "https://www.transat.com/en-CA/deals/all-inclusive-vacation"),
    ("redtag.ca", "https://www.redtag.ca/"),
    ("itravel2000", "https://www.itravel2000.com/"),
]
