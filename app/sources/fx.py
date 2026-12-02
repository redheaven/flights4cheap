"""Exchange rates, for the few numbers F4C keeps in CAD itself (ground fare guesses, the value of an hour).

Prices from Travelpayouts and Google already come in the currency the user picked; these rates never touch them."""
from __future__ import annotations

from typing import Protocol

import httpx

from app.cache import ApiCache, cache_key
from app.sources import SourceError

API = "https://api.frankfurter.dev/v1/latest"  # ECB reference rates, free, no key
TTL = 12 * 3600  # the ECB publishes once a working day

# Used only when the rate service can't be reached; rough is fine for ranking and "≈" estimates.
FALLBACK_PER_CAD = {"cad": 1.0, "usd": 0.70, "eur": 0.64, "nok": 6.9, "gbp": 0.55, "mxn": 13.5}


class Rates(Protocol):
    async def rate(self, src: str, dst: str) -> float: ...


def fallback_rate(src: str, dst: str) -> float:
    a, b = FALLBACK_PER_CAD.get(src.lower()), FALLBACK_PER_CAD.get(dst.lower())
    return b / a if a and b else 1.0


class FrankfurterRates:
    def __init__(self, client: httpx.AsyncClient, cache: ApiCache):
        self._client = client
        self._cache = cache

    async def _fetch(self, base: str) -> dict:
        try:
            resp = await self._client.get(API, params={"base": base}, timeout=20)
            resp.raise_for_status()
            return resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SourceError(f"exchange rates: {exc.__class__.__name__}") from None

    async def rate(self, src: str, dst: str) -> float:
        src, dst = src.upper(), dst.upper()
        if src == dst:
            return 1.0
        try:
            body = await self._cache.get_or_fetch(cache_key("fx", {"base": src}), TTL, lambda: self._fetch(src))
            return float(body["rates"][dst])
        except (SourceError, KeyError, TypeError, ValueError):
            return fallback_rate(src, dst)


class FixedRates:
    """Demo and tests: the fallback table, no network."""

    async def rate(self, src: str, dst: str) -> float:
        return 1.0 if src.lower() == dst.lower() else fallback_rate(src, dst)
