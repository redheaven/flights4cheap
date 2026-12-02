"""Adapter for the Travelpayouts (Aviasales) Data API: cached fares found by real searches."""
from __future__ import annotations

import logging
from datetime import datetime

import httpx

from app.i18n import tr
from app.cache import ApiCache, cache_key
from app.models import Offer
from app.sources import SourceError, SourceQuery

log = logging.getLogger(__name__)

API_URL = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
SITE_URL = "https://www.aviasales.com"


class TravelpayoutsSource:
    name = "travelpayouts"

    def __init__(self, token: str, client: httpx.AsyncClient, market: str = "", cache: ApiCache | None = None,
                 ttl: float = 3 * 3600):
        if not token:
            raise ValueError("TRAVELPAYOUTS_TOKEN is not set")
        self._token = token
        self._client = client
        self._market = market
        self._cache = cache
        self._ttl = ttl

    async def fetch(self, query: SourceQuery) -> list[Offer]:
        params = {
            "origin": query.origin,
            "departure_at": query.month,
            "one_way": str(query.one_way).lower(),
            "direct": str(query.direct_only).lower(),
            "currency": query.currency,
            "sorting": "price",
            "unique": "false",
            "limit": 1000,
        }
        if query.destination:
            params["destination"] = query.destination
        if self._market:
            params["market"] = self._market
        body = (await self._cache.get_or_fetch(cache_key("travelpayouts", params), self._ttl, lambda: self._get(params))
                if self._cache else await self._get(params))
        currency = (body.get("currency") or query.currency).lower()
        offers = []
        for row in body.get("data") or []:
            try:
                offers.append(parse_row(row, currency))
            except (KeyError, ValueError) as exc:
                log.debug("skipping malformed row %s: %s", row, exc)
        return offers

    async def _get(self, params: dict) -> dict:
        try:
            # Token in a header so it never shows up in access logs or error messages.
            resp = await self._client.get(API_URL, params=params, headers={"X-Access-Token": self._token})
        except httpx.HTTPError as exc:
            raise SourceError(tr("Travelpayouts недоступен: {name}", name=exc.__class__.__name__)) from exc
        if resp.status_code == 401:
            raise SourceError(tr("Travelpayouts отклонил токен (401). Проверь TRAVELPAYOUTS_TOKEN."))
        if resp.status_code == 429:
            raise SourceError(tr("Travelpayouts: слишком много запросов (429), попробуй позже."))
        if resp.status_code >= 400:
            raise SourceError(tr("Travelpayouts вернул {code}", code=resp.status_code))
        body = resp.json()
        if not body.get("success", True):
            raise SourceError(f"Travelpayouts: {body.get('error') or tr('неизвестная ошибка')}")
        return body


def parse_row(row: dict, currency: str) -> Offer:
    ret = row.get("return_at")
    link = row.get("link") or ""
    return Offer(
        origin=row["origin"],
        destination=row["destination"],
        origin_airport=row.get("origin_airport") or row["origin"],
        destination_airport=row.get("destination_airport") or row["destination"],
        depart_at=datetime.fromisoformat(row["departure_at"]),
        return_at=datetime.fromisoformat(ret) if ret else None,
        price=float(row["price"]),
        currency=currency,
        airline=row.get("airline") or "",
        flight_number=str(row.get("flight_number") or ""),
        stops=int(row.get("transfers") or 0),
        return_stops=int(row.get("return_transfers") or 0),
        duration_minutes=int(row.get("duration_to") or row.get("duration") or 0),
        return_duration_minutes=int(row.get("duration_back") or 0),
        link=f"{SITE_URL}{link}" if link.startswith("/") else link,
        source="travelpayouts",
    )
