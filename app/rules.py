"""Pure: judge an itinerary against the traveller profile (layover length, visas, hotel need)."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.i18n import tr
from app.models import Itinerary, Layover, Profile
from app.places import Places
from app.visas import VisaHint, hint


@dataclass(frozen=True)
class LayoverCheck:
    layover: Layover
    country: str
    visa: VisaHint
    too_short: bool
    too_long: bool
    needs_hotel: bool


@dataclass(frozen=True)
class ItineraryCheck:
    itinerary: Itinerary
    layovers: list[LayoverCheck]
    entry: VisaHint
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(c.too_short or c.too_long or c.visa.status == "visa" for c in self.layovers)


def needs_hotel(lay: Layover, profile: Profile) -> bool:
    # A long overnight wait, or any wait so long that a bed beats a bench.
    return lay.minutes >= profile.hotel_after_hours * 60 and (lay.overnight or lay.minutes >= 12 * 60)


def check(it: Itinerary, profile: Profile, places: Places, table=None) -> ItineraryCheck:
    checks, warnings = [], []
    for lay in it.layovers:
        country = places.country_of(lay.airport)
        # Changing airports means landside travel, so it counts as entering the country.
        transit = not lay.changes_airport
        checks.append(LayoverCheck(
            layover=lay,
            country=country,
            visa=hint(country, profile.passport, profile.visas, transit=transit, table=table),
            too_short=lay.minutes < profile.min_layover_minutes,
            too_long=lay.minutes > profile.max_layover_minutes,
            needs_hotel=needs_hotel(lay, profile),
        ))
        if lay.changes_airport:
            warnings.append(tr("Смена аэропорта: {a} → {b}", a=lay.airport, b=lay.next_airport))
    if "Separate tickets" in it.extensions or "Self transfer" in it.extensions:
        warnings.append(tr("Отдельные билеты: при опоздании рейса пересадку никто не гарантирует"))
    entry = hint(places.country_of(it.destination), profile.passport, profile.visas, transit=False, table=table)
    return ItineraryCheck(itinerary=it, layovers=checks, entry=entry, warnings=warnings)


def transit_blocklist(profile: Profile, airports_by_country: dict[str, list[str]]) -> list[str]:
    """Airports to exclude as connections when the profile would need a visa there."""
    if not profile.avoid_visa_transits:
        return []
    out = []
    for country, airports in airports_by_country.items():
        if hint(country, profile.passport, profile.visas, transit=True).status == "visa":
            out.extend(airports)
    return out
