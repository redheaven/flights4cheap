"""Search links into tour operators' own sites, pre-filled with the package's dates, nights and travellers.

None of them has a public API; these are the same results-page URLs their sites link to themselves."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import urlencode

@dataclass(frozen=True)
class OperatorLink:
    name: str
    url: str
    precise: bool  # True when destination and dates are both pre-filled


def _softvoyage(base: str, agency: str, origin: str, dest: str, depart: date, nights: int, adults: int, lang: str,
                **extra) -> str:
    params = {"gateway_dep": origin, "dest_dep": dest, "date_dep": depart.strftime("%Y%m%d"), "duration": nights,
              "price_max": 999999, "searchtype": "PA", "code_ag": agency, "language": lang, "nb_rooms": 1,
              "nb_adult_forf": adults, "nb_adult": adults, "nb_child_forf": 0, "nb_child": 0, "alias": extra.pop("alias", agency),
              **extra}
    return f"{base}?{urlencode(params)}"


def operator_links(origin: str, dest_iata: str, city: str, depart: date, nights: int, adults: int,
                   hotel: str = "", lang: str = "en", stars: tuple[int, ...] = ()) -> list[OperatorLink]:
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
    booking = {"checkin": depart.isoformat(), "checkout": ret.isoformat(), "group_adults": adults, "no_rooms": 1, "group_children": 0}
    if stars:
        booking["nflt"] = ";".join(f"class={s}" for s in stars)
    links.append(OperatorLink("Booking.com", "https://www.booking.com/searchresults.html?" + urlencode({"ss": city, **booking}), True))
    if hotel:
        links.append(OperatorLink("Booking.com (" + hotel + ")", "https://www.booking.com/searchresults.html?" + urlencode(
            {"ss": f"{hotel}, {city}", **{k: v for k, v in booking.items() if k != "nflt"}}), True))
    return links


# Sites without a results URL we can fill in; their home pages are the best we can do.
GENERIC = [
    ("Sunwing", "https://www.sunwing.ca/en/"),
    ("Air Canada Vacations", "https://vacations.aircanada.com/en/"),
    ("Air Transat", "https://www.transat.com/en-CA/deals/all-inclusive-vacation"),
    ("redtag.ca", "https://www.redtag.ca/"),
    ("itravel2000", "https://www.itravel2000.com/"),
]
