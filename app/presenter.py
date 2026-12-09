"""Turn offers and deals into display-ready dicts (names, flags, links, formatted prices)."""
from __future__ import annotations

from urllib.parse import quote

from app.i18n import day_month, plural, tr, weekday
from app.models import Deal, Offer
from app.places import Places

CURRENCY_SYMBOLS = {"cad": "C$", "usd": "US$", "eur": "€", "gbp": "£", "mxn": "MX$", "rub": "₽", "uah": "₴"}
SUFFIX_SYMBOLS = {"nok": "kr", "sek": "kr", "dkk": "kr"}  # Scandinavian crowns go after the number


def flag(country_code: str) -> str:
    cc = (country_code or "").upper()
    if len(cc) != 2 or not cc.isalpha():
        return "🌍"
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in cc)


def money(amount: float, currency: str) -> str:
    sym = CURRENCY_SYMBOLS.get(currency.lower())
    num = f"{amount:,.0f}".replace(",", " ")
    if currency.lower() in SUFFIX_SYMBOLS:
        return f"{num} {SUFFIX_SYMBOLS[currency.lower()]}"
    return f"{sym}{num}" if sym else f"{num} {currency.upper()}"


def short_date(d) -> str:
    return f"{day_month(d)}, {weekday(d)}"


def duration(minutes: int) -> str:
    if not minutes:
        return ""
    h, m = divmod(minutes, 60)
    return tr("{h} ч {m} мин", h=h, m=f"{m:02d}") if h else tr("{m} мин", m=m)


def stops_label(stops: int) -> str:
    if stops < 0:
        return ""  # unknown, e.g. Google's calendar prices
    return tr("без пересадок") if stops == 0 else f"{stops} {plural(stops, 'stop')}"


def google_flights_url(o: Offer) -> str:
    q = f"Flights to {o.destination} from {o.origin} on {o.depart_at.date().isoformat()}"
    q += f" through {o.return_at.date().isoformat()}" if o.return_at else " oneway"
    return "https://www.google.com/travel/flights?q=" + quote(q)


def aviasales_url(o: Offer, passengers: int = 1) -> str:
    if o.link and passengers == 1:
        return o.link
    path = f"{o.origin}{o.depart_at:%d%m}{o.destination}"
    if o.return_at:
        path += f"{o.return_at:%d%m}"
    return f"https://www.aviasales.com/search/{path}{passengers}"


def _city_name(places: Places, code: str) -> str:
    c = places.city(code)
    return c.name if c else code


def legs_view(o: Offer, places: Places) -> list[dict]:
    """Self-transfer: each flight with its own price and booking link; outbound first."""
    return [{
        "route": f"{leg.origin_airport} → {leg.destination_airport}",
        "when": f"{short_date(leg.depart_at)} {leg.depart_at:%H:%M}",
        "airline_name": places.airline(leg.airline) or leg.airline,
        "price_text": money(leg.price, o.currency),
        "link": leg.link,
        "back": i > o.stops,
    } for i, leg in enumerate(o.legs)]


def stops_text(o: Offer, places: Places) -> str:
    if not o.legs:
        return stops_label(max(o.stops, o.return_stops))
    hubs = list(dict.fromkeys(_city_name(places, leg.destination_airport)
                              for i, leg in enumerate(o.legs[:-1]) if i != o.stops))
    return "🔁 " + tr("через {via}, отдельные билеты", via=", ".join(hubs))


def offer_view(o: Offer, places: Places, passengers: int = 1) -> dict:
    city = places.city(o.destination)
    origin = places.city(o.origin)
    airlines = list(dict.fromkeys(leg.airline for leg in o.legs)) or ([o.airline] if o.airline else [])
    return {
        "origin": o.origin,
        "origin_name": origin.name if origin else o.origin,
        "destination": o.destination,
        "destination_airport": o.destination_airport,
        "city": city.name if city else o.destination,
        "country": city.country if city else "",
        "country_code": city.country_code if city else "",
        "flag": flag(city.country_code if city else ""),
        "price": o.price,
        "total": o.price * passengers,
        "currency": o.currency,
        "price_text": money(o.price, o.currency),
        "total_text": money(o.price * passengers, o.currency),
        "depart_at": o.depart_at.isoformat(),
        "return_at": o.return_at.isoformat() if o.return_at else None,
        "depart_text": short_date(o.depart_at),
        "return_text": short_date(o.return_at) if o.return_at else "",
        "nights": o.nights,
        "airline": o.airline,
        "airline_name": " + ".join(places.airline(a) or a for a in airlines),
        "flight_number": o.flight_number,
        "stops": o.stops,
        "return_stops": o.return_stops,
        "stops_text": stops_text(o, places),
        "legs": legs_view(o, places),
        "bag_fee": o.bag_fee, "bag_fee_text": money(o.bag_fee, o.currency) if o.bag_fee else "",
        "duration_minutes": o.duration_minutes,
        "duration_text": duration(o.duration_minutes),
        "book_url": aviasales_url(o, passengers),
        "google_url": google_flights_url(o),
        "source": o.source,
    }


def deal_view(d: Deal, places: Places, passengers: int = 1) -> dict:
    v = offer_view(d.offer, places, passengers)
    v.update({
        "change_pct": round(d.change_pct, 1) if d.change_pct is not None else None,
        "previous_text": money(d.stats.previous, d.offer.currency) if d.stats.previous else "",
        "lowest_text": money(d.stats.lowest, d.offer.currency) if d.stats.lowest else "",
        "median_text": money(d.stats.median, d.offer.currency) if d.stats.median else "",
        "new_low": d.new_low,
        "big_drop": d.big_drop,
        "verified": d.verified,
        "package": d.package,
    })
    return v
