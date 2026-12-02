"""API cache: reuse within TTL, one call for concurrent identical requests, short life for empty answers."""
import asyncio

import pytest

from app.cache import ApiCache, cache_key


class MemStore:
    def __init__(self):
        self.rows = {}
        self.now = 1000.0

    def cache_read(self, key):
        return self.rows.get(key)

    def cache_put(self, key, body):
        self.rows[key] = (self.now, body)


def make():
    store = MemStore()
    return store, ApiCache(store, clock=lambda: store.now)


def test_reuses_until_ttl_expires():
    store, cache = make()
    calls = []

    async def fetch():
        calls.append(1)
        return {"n": len(calls)}

    async def run():
        k = cache_key("serpapi", {"q": 1})
        assert await cache.get_or_fetch(k, 100, fetch) == {"n": 1}
        store.now += 99
        assert await cache.get_or_fetch(k, 100, fetch) == {"n": 1}
        store.now += 2
        assert await cache.get_or_fetch(k, 100, fetch) == {"n": 2}
    asyncio.run(run())
    assert len(calls) == 2 and cache.summary()["serpapi"] == {"hit": 1, "shared": 0, "miss": 2}


def test_concurrent_identical_requests_share_one_call():
    _, cache = make()
    calls = []

    async def fetch():
        calls.append(1)
        await asyncio.sleep(0.01)
        return {"ok": True}

    async def run():
        k = cache_key("travelpayouts", {"origin": "YWG"})
        return await asyncio.gather(*(cache.get_or_fetch(k, 100, fetch) for _ in range(5)))
    results = asyncio.run(run())
    assert results == [{"ok": True}] * 5 and len(calls) == 1


def test_empty_answers_expire_sooner_and_errors_are_not_cached():
    store, cache = make()

    async def empty():
        return {}

    async def boom():
        raise RuntimeError("down")

    async def run():
        k = cache_key("serpapi", {"q": "none"})
        await cache.get_or_fetch(k, 600, empty, ttl_for=lambda b: 600 if b else 60)
        store.now += 61
        assert cache._fresh(k) is None
        k2 = cache_key("serpapi", {"q": "err"})
        with pytest.raises(RuntimeError):
            await cache.get_or_fetch(k2, 600, boom)
        assert store.cache_read(k2) is None
    asyncio.run(run())


def test_key_ignores_param_order():
    assert cache_key("x", {"a": 1, "b": 2}) == cache_key("x", {"b": 2, "a": 1})
