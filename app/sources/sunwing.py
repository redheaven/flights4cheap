"""Sunwing's own destination ids, so a package can link straight to their results page.

Their results URL wants internal ids (Cancun is "2_3049111_24": Cancun, Playa Mujeres, Riviera Maya), not
IATA codes. Their search box reads them per departure city from this public endpoint; so do we, once a week."""
from __future__ import annotations

import logging

import httpx

from app.cache import ApiCache, cache_key

log = logging.getLogger(__name__)

API = "https://infoservice.sunwingtravelgroup.com/search/destination/group"
USER_AGENT = "F4C personal travel planner (self-hosted)"
TTL = 7 * 86400


def parse_destinations(body: dict) -> dict[str, str]:
    """IATA airport -> Sunwing destination ids for every resort area served from it, joined the way they join them."""
    ids: dict[str, list[str]] = {}
    for region in body.get("Regions") or []:
        for group in region.get("DestinationGroups") or []:
            for d in group.get("Destinations") or []:
                code, provider = d.get("Code") or "", d.get("ProviderCode") or ""
                if len(code) < 3 or not provider:
                    continue
                # The first three letters of their code are the airport (CUNRM is Riviera Maya, flown into CUN).
                bucket = ids.setdefault(code[:3].upper(), [])
                for part in provider.split("_"):  # their own lists repeat ids ("9_9_156")
                    if part and part not in bucket:
                        bucket.append(part)
    return {airport: "_".join(parts) for airport, parts in ids.items()}


class SunwingDestinations:
    def __init__(self, client: httpx.AsyncClient, cache: ApiCache):
        self._client, self._cache = client, cache

    async def _fetch(self, gateway: str) -> dict:
        resp = await self._client.get(API, params={"lang": "en", "type": "package", "alias": "btd", "dep": gateway},
                                      headers={"User-Agent": USER_AGENT}, timeout=20)
        resp.raise_for_status()
        return resp.json()

    async def ids(self, gateway: str) -> dict[str, str]:
        """Destination ids by airport for one departure city; empty when Sunwing doesn't fly from it or is down."""
        try:
            body = await self._cache.get_or_fetch(cache_key("sunwing", {"dep": gateway}), TTL, lambda: self._fetch(gateway))
        except (httpx.HTTPError, ValueError) as exc:
            log.info("Sunwing destinations for %s unavailable: %s", gateway, exc.__class__.__name__)
            return {}
        return parse_destinations(body if isinstance(body, dict) else {})
