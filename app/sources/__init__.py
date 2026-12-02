"""Price sources: anything that can answer 'flights from X in month M'."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.models import Offer


class SourceError(RuntimeError):
    """The price source refused or failed; the message is safe to show to the user."""


@dataclass(frozen=True)
class SourceQuery:
    origin: str
    destination: str | None  # None = anywhere
    month: str  # YYYY-MM
    one_way: bool
    direct_only: bool
    currency: str
    min_nights: int = 1  # round trips; low-cost sources pair one-way fares themselves
    max_nights: int = 30
    date_from: date | None = None  # the search window inside the month: sources that return one fare per
    date_to: date | None = None    # destination must pick it from these days, not from the whole month


class PriceSource(Protocol):
    name: str

    async def fetch(self, query: SourceQuery) -> list[Offer]: ...
