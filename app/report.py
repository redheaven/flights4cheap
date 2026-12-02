"""Build the daily report: an HTML page/email and Telegram-sized text chunks."""
from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.places import Places
from app.i18n import day_month, tr
from app.presenter import deal_view, money
from app.service import WatchResult

TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)
TELEGRAM_LIMIT = 3900  # API limit is 4096; leave room for the footer


@dataclass
class Report:
    title: str
    html: str
    telegram: list[str]
    summary: dict
    worth_sending: bool


def _with_alt(deal: dict, alt: tuple[str, dict[str, float]] | None) -> dict:
    """Add "≈ 3 440 kr" when the deal is priced in another currency than the reader's own."""
    if alt:
        cur, rates = alt
        src = (deal.get("currency") or "").lower()
        if src and src != cur and src in rates:
            deal["alt_text"] = "≈ " + money(deal["price"] * rates[src], cur)
    return deal


def _section(result: WatchResult, places: Places, alt: tuple[str, dict[str, float]] | None = None) -> dict:
    w = result.watch
    if w.kind == "tours":
        tp = w.tour
        return {
            "name": w.name, "tours": True,
            "trip": "🏝 " + tr("тур") + " · " + tr("{n} ноч.", n=tp.nights) + (" · all-inclusive" if tp.all_inclusive else ""),
            "origins": tp.origin, "window": f"{day_month(tp.depart_from)} – {day_month(tp.depart_to)}", "nights": "",
            "passengers": tp.adults, "destinations": result.destinations, "error": result.error,
            "deals": [_with_alt(deal_view(d, places, tp.adults), alt) for d in result.deals], "flagged": len(result.flagged),
        }
    p = w.params
    return {
        "name": result.watch.name,
        "trip": tr("туда-обратно") if p.trip_type == "round_trip" else tr("в одну сторону"),
        "origins": ", ".join(p.origins),
        "window": f"{day_month(p.depart_from)} – {day_month(p.depart_to)}",
        "nights": tr("{a}–{b} ноч.", a=p.min_nights, b=p.max_nights) if p.trip_type == "round_trip" else "",
        "passengers": p.passengers,
        "destinations": result.destinations,
        "error": result.error,
        "deals": [_with_alt(deal_view(d, places, p.passengers), alt) for d in result.deals],
        "flagged": len(result.flagged),
    }


def _telegram(title: str, sections: list[dict], report_url: str) -> list[str]:
    blocks = [f"✈️ <b>{html.escape(title)}</b>"]
    for s in sections:
        lines = [f"\n<b>{html.escape(s['name'])}</b> · {s['trip']} · {s['window']} · 👥 {s['passengers']} {tr('пасс.')}"]
        if s["error"]:
            lines.append(f"⚠️ {html.escape(s['error'])}")
        elif not s["deals"]:
            lines.append(tr("Ничего не нашлось под эти фильтры."))
        for d in s["deals"]:
            badges = ""
            if d["change_pct"] is not None and abs(d["change_pct"]) >= 1:
                badges += f" {'↓' if d['change_pct'] < 0 else '↑'}{abs(d['change_pct']):.0f}%"
            if d["new_low"]:
                badges += " 🔥 " + tr("минимум")
            elif d["big_drop"]:
                badges += " 🔻"
            when = d["depart_text"] + (f" → {d['return_text']} · " + tr("{n} ноч.", n=d["nights"]) if d["return_text"] else "")
            details = " · ".join(x for x in (when, d["stops_text"], d["airline_name"]) if x)
            total = f" ({tr('{total} за {n}', total=d['total_text'], n=s['passengers'])})" if s["passengers"] > 1 else ""
            alt = f" · {d['alt_text']}" if d.get("alt_text") else ""
            lines.append(
                f"{d['flag']} <a href=\"{html.escape(d['book_url'])}\">{html.escape(d['city'])}</a>"
                f" — <b>{d['price_text']}</b>{alt}{total}{badges}\n      <i>{html.escape(details)}</i>"
            )
            if d.get("legs"):
                lines.append("      🎫 " + " · ".join(
                    f"<a href=\"{html.escape(x['link'])}\">{html.escape(x['route'])}</a> {x['price_text']}" for x in d["legs"]))
            pk = d.get("package")
            if pk:
                stars = "★" * (pk["hotel_stars"] or 0)
                lines.append(f"      🏨 {html.escape(pk['hotel_name'])} {stars} · "
                             + tr("перелёт {f} + отель {h} на человека", f=pk["flight_pp_text"], h=pk["hotel_pp_text"]))
            v = d.get("verified")
            if v and v.get("ok_count"):
                lines.append(f"      ✅ <a href=\"{html.escape(v['google_url'])}\">Google Flights</a>: {v['price_text']}, "
                             + tr("{n} вар. под твои правила пересадок", n=v["ok_count"]))
            elif v and "ok_count" in v:
                lines.append("      ⛔ " + tr("В Google Flights нет вариантов под твои правила пересадок"))
        blocks.append("\n".join(lines))
    if report_url:
        blocks.append(f"\n<a href=\"{html.escape(report_url)}\">{tr('Открыть полный отчёт →')}</a>")

    chunks, cur = [], ""
    for b in blocks:
        if cur and len(cur) + len(b) + 1 > TELEGRAM_LIMIT:
            chunks.append(cur)
            cur = ""
        cur = f"{cur}\n{b}" if cur else b
    if cur:
        chunks.append(cur)
    return [c[:4096] for c in chunks]


def build(results: list[WatchResult], places: Places, now: datetime, public_url: str = "",
          alt: tuple[str, dict[str, float]] | None = None) -> Report:
    """alt: the reader's currency and rates into it from each deal currency, for an "≈" next to foreign prices."""
    title = tr("Дешёвые билеты · {date}", date=day_month(now))
    sections = [_section(r, places, alt) for r in results]
    all_deals = [d for s in sections for d in s["deals"]]
    cheapest = min(all_deals, key=lambda d: d["price"], default=None)
    summary = {
        "watches": len(sections),
        "deals": len(all_deals),
        "flagged": sum(s["flagged"] for s in sections),
        "errors": sum(1 for s in sections if s["error"]),
        "cheapest": {"city": cheapest["city"], "flag": cheapest["flag"], "price_text": cheapest["price_text"],
                     "alt_text": cheapest.get("alt_text", "")} if cheapest else None,
    }
    page = TEMPLATES.get_template("report.html").render(
        title=title, sections=sections, summary=summary, generated=now.strftime("%Y-%m-%d %H:%M"),
        public_url=public_url.rstrip("/"), t=tr,
    )
    worth = any(r.watch.report_always or r.flagged or r.error for r in results)
    report_url = f"{public_url.rstrip('/')}/#/reports" if public_url else ""
    return Report(title=title, html=page, telegram=_telegram(title, sections, report_url),
                  summary=summary, worth_sending=worth)
