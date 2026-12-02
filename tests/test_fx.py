import asyncio

import httpx

from app.cache import ApiCache
from app.presenter import money
from app.sources.fx import FixedRates, FrankfurterRates, fallback_rate


def test_nok_is_written_after_the_number():
    assert money(12345, "nok") == "12 345 kr" and money(500, "cad") == "C$500"


def test_fallback_and_fixed_rates():
    assert fallback_rate("cad", "nok") == 6.9 and fallback_rate("cad", "xyz") == 1.0
    assert asyncio.run(FixedRates().rate("nok", "nok")) == 1.0


def _cache(tmp_path):
    from app.db import Database, Repository
    return ApiCache(Repository(Database(tmp_path / "t.db")))


def test_frankfurter_rate_is_cached(tmp_path):
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(str(req.url))
        return httpx.Response(200, json={"base": "CAD", "rates": {"NOK": 6.87, "USD": 0.70}})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            fx = FrankfurterRates(client, _cache(tmp_path))
            return await fx.rate("cad", "nok"), await fx.rate("cad", "usd"), await fx.rate("cad", "cad")

    got = asyncio.run(run())
    assert got == (6.87, 0.70, 1.0) and len(calls) == 1


def test_frankfurter_down_uses_fallback(tmp_path):
    def handler(req):
        return httpx.Response(503)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await FrankfurterRates(client, _cache(tmp_path)).rate("cad", "nok")

    assert asyncio.run(run()) == 6.9
