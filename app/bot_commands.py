"""Telegram commands: search from the chat and manage watches without opening the site."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlencode

from app.i18n import tr
from app.models import SearchParams
from app.presenter import offer_view
from app.sources import SourceError

FIND = {"/find", "/f", "/найди", "/знайди"}
WATCHES = {"/watches", "/подписки", "/підписки"}
HELP = {"/help", "/помощь", "/допомога"}

_DATE = r"(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?"
_DATES = re.compile(_DATE + r"(?:\s*[-–—]\s*" + _DATE + r")?")


@dataclass(frozen=True)
class FindRequest:
    place: str
    depart: date
    ret: date | None


def _day(d: str, m: str, y: str | None, today: date, after: date | None = None) -> date:
    if y:
        return date(int(y) + (2000 if len(y) == 2 else 0), int(m), int(d))
    day = date(today.year, int(m), int(d))
    floor = after or today
    return day if day >= floor else date(day.year + 1, day.month, day.day)


def parse_find(text: str, today: date) -> FindRequest | None:
    """'/find Gdansk 10.01-17.01' -> place and dates; a date without a year is the next one to come."""
    parts = text.strip().split(maxsplit=1)
    if len(parts) < 2:
        return None
    m = _DATES.search(parts[1])
    if not m:
        return None
    place = parts[1][:m.start()].strip(" ,")
    if not place:
        return None
    try:
        depart = _day(m.group(1), m.group(2), m.group(3), today)
        ret = _day(m.group(4), m.group(5), m.group(6), today, after=depart) if m.group(4) else None
    except ValueError:
        return None
    return FindRequest(place, depart, ret)


def search_link(public_url: str, origin: str, dest: str, req: FindRequest) -> str:
    q = {"from": origin, "to": dest, "d": req.depart.isoformat(), **({"r": req.ret.isoformat()} if req.ret else {})}
    return f"{public_url.rstrip('/')}/#/search?{urlencode(q)}" if public_url else ""


async def find_reply(req: FindRequest, profile, places, flights, trips, public_url: str, lang: str) -> str:
    """The answer to /find: free sources first, Google Flights when they have nothing."""
    hits = places.search(req.place, limit=1)
    if not hits:
        return tr("Не знаю такого города: {q}", q=html.escape(req.place))
    dest = hits[0]
    nights = (req.ret - req.depart).days if req.ret else 0
    p = SearchParams(origins=[profile.home], destinations=[dest.code], trip_type="round_trip" if req.ret else "one_way",
                     depart_from=req.depart, depart_to=req.depart, min_nights=nights, max_nights=nights,
                     currency=profile.currency, bags="cabin" if profile.carry_on_bags else "none")
    when = req.depart.strftime("%d.%m") + (f"–{req.ret.strftime('%d.%m')}" if req.ret else "")
    head = f"✈️ <b>{html.escape(places.city_name(profile.home, lang) or profile.home)} → " \
           f"{html.escape(places.city_name(dest.code, lang) or dest.name)}</b> · {when}"
    lines = []
    try:
        offers = sorted(await flights.search(p), key=lambda o: o.price)[:5]
    except SourceError:
        offers = []
    for o in offers:
        v = offer_view(o, places)
        details = " · ".join(x for x in (v["stops_text"], v["airline_name"]) if x)
        lines.append(f"• <a href=\"{html.escape(v['book_url'])}\"><b>{v['price_text']}</b></a> {html.escape(details)}")
    if not lines and trips and trips.google.name != "none":
        try:
            view = await trips.check_flights(profile.home, [dest.code], req.depart, req.ret, 1, profile.currency)
        except SourceError as exc:
            return head + "\n" + tr("Не получилось: {e}", e=html.escape(str(exc)))
        for it in [i for i in view["itineraries"] if i["ok"]][:5]:
            lines.append(f"• <b>{it['price_text']}</b> {html.escape(' + '.join(it['airlines']))} · {it['duration_text']}")
        if lines and view.get("google_url"):
            lines.append(f"<a href=\"{html.escape(view['google_url'])}\">{tr('Купить в Google Flights')}</a>")
    if not lines:
        lines.append(tr("Ничего не нашлось на эти даты."))
    link = search_link(public_url, profile.home, dest.code, req)
    if link:
        lines.append(f"\n<a href=\"{html.escape(link)}\">{tr('Открыть в F4C')}</a>")
    return head + "\n" + "\n".join(lines)


def help_text() -> str:
    return "\n".join([tr("Команды:"),
                      tr("/find Гданьск 10.01-17.01: цены из твоего города на эти даты (без второй даты в одну сторону)"),
                      tr("/watches: подписки, пауза и включение"), tr("/help: эта подсказка")])
