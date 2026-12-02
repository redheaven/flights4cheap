"""Pure: transit/entry hints for a passport. A hint, not legal advice: the airline or Timatic has the final word."""
from __future__ import annotations

from dataclasses import dataclass

from app.i18n import tr
from app.visadata import Entry, VisaTable

SCHENGEN = {
    "AT", "BE", "BG", "CH", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IS", "IT",
    "LI", "LT", "LU", "LV", "MT", "NL", "NO", "PL", "PT", "RO", "SE", "SI", "SK",
}
# Used only when the Passport Index data isn't available.
VISA_FREE = {
    "UA": SCHENGEN | {"UA", "CY", "IE", "TR", "GE", "MD", "AL", "ME", "RS", "MK", "BA", "IL"},
}
# No airside transit: every connection goes through immigration.
NO_STERILE_TRANSIT = {"US", "CA"}
# Countries that usually admit holders of a valid US/Canadian visa; rules change, so these stay "check".
US_CA_VISA_ACCEPTED = {"MX", "CR", "PA", "DO", "CO", "PE", "GT", "BZ"}


@dataclass(frozen=True)
class VisaHint:
    status: str  # ok | check | visa
    note: str
    kind: str = ""  # Passport Index category, when known
    days: int | None = None


def _free_note(e: Entry) -> str:
    return tr("Безвиз, до {n} дней", n=e.days) if e.days else tr("Безвиз")


def hint(country: str, passport: str, visas: list[str], transit: bool, table: VisaTable | None = None) -> VisaHint:
    c, p = (country or "").upper(), passport.upper()
    if not c:
        return VisaHint("check", tr("Страна неизвестна, проверь правила"))
    if c == p:
        return VisaHint("ok", tr("Своя страна"), "home")
    if c in visas:
        note = "Виза есть" + (". В США нет транзитной зоны: паспортный контроль и таможня на пересадке" if c == "US" and transit else "")
        return VisaHint("ok", tr(note), "visa_held")

    e = table.entry(p, c) if table else None
    if e is None:
        return _fallback(c, p, visas, transit)
    us_ca_holder = bool({"US", "CA"} & set(visas))
    if e.kind in ("free", "home"):
        return VisaHint("ok", _free_note(e), e.kind, e.days)
    if e.kind == "arrival":
        return VisaHint("ok", tr("Виза по прилёту"), e.kind)
    if e.kind == "banned":
        return VisaHint("visa", tr("Въезд закрыт"), e.kind)
    if e.kind == "eta":
        note = tr("Нужно разрешение даже для транзита (ETA/ESTA)") if transit and c in NO_STERILE_TRANSIT \
            else tr("Нужно электронное разрешение (ETA/ESTA), оформляется онлайн")
        return VisaHint("check", note, e.kind)
    if transit and c in NO_STERILE_TRANSIT:
        return VisaHint("visa", tr("Нужна виза даже для транзита"), e.kind)
    if c == "GB" and transit:
        note = tr("Транзит: может понадобиться DATV; с визой США/Канады обычно есть исключение")
        return VisaHint("check" if us_ca_holder else "visa", note, e.kind)
    if c in US_CA_VISA_ACCEPTED and us_ca_holder:
        return VisaHint("check", tr("Обычно пускают с действующей визой США/Канады, проверь"), e.kind)
    if e.kind == "evisa":
        if transit:
            return VisaHint("check", tr("Транзит без выхода из аэропорта обычно без визы; для выхода в город нужна электронная виза"), e.kind)
        return VisaHint("check", tr("Нужна электронная виза, оформляется онлайн"), e.kind)
    if transit:
        return VisaHint("check", tr("Транзит без выхода из аэропорта обычно без визы, проверь у авиакомпании; для выхода в город нужна виза"), e.kind)
    return VisaHint("visa", tr("Нужна виза"), e.kind)


def _fallback(c: str, p: str, visas: list[str], transit: bool) -> VisaHint:
    if c in VISA_FREE.get(p, set()):
        return VisaHint("ok", tr("Безвиз" + (" (Шенген)" if c in SCHENGEN else "")))
    if c in NO_STERILE_TRANSIT:
        return VisaHint("visa", tr("Нужна виза даже для транзита"))
    if c == "GB" and transit:
        note = tr("Транзит: может понадобиться DATV; с визой США/Канады обычно есть исключение")
        return VisaHint("check" if {"US", "CA"} & set(visas) else "visa", note)
    if c in US_CA_VISA_ACCEPTED and {"US", "CA"} & set(visas):
        return VisaHint("check", tr("Обычно пускают с действующей визой США/Канады, проверь"))
    return VisaHint("check", tr("Проверь правила транзита" if transit else "Проверь правила въезда"))
