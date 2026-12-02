"""Response cache for external APIs: persistent (SQLite), per-response TTL, and identical in-flight requests share one call."""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections import Counter
from typing import Awaitable, Callable, Protocol


class JsonStore(Protocol):
    def cache_read(self, key: str) -> tuple[float, str] | None: ...
    def cache_put(self, key: str, body: str) -> None: ...


def cache_key(namespace: str, params: dict) -> str:
    return f"{namespace}:" + hashlib.sha256(json.dumps(params, sort_keys=True, default=str).encode()).hexdigest()


class ApiCache:
    def __init__(self, store: JsonStore, clock: Callable[[], float] = time.time):
        self.store = store
        self.clock = clock
        self._inflight: dict[str, asyncio.Future] = {}
        self.stats: Counter = Counter()  # "<namespace>:hit|shared|miss", since start

    def _fresh(self, key: str) -> dict | None:
        row = self.store.cache_read(key)
        if not row:
            return None
        created, raw = row
        try:
            env = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(env, dict) or "ttl" not in env or self.clock() - created > env["ttl"]:
            return None
        return env["body"]

    async def get_or_fetch(self, key: str, ttl: float, fetch: Callable[[], Awaitable[dict]],
                           ttl_for: Callable[[dict], float] | None = None) -> dict:
        """Cached body while fresh; otherwise one fetch however many callers ask at once.

        ttl_for lets a response pick its own lifetime, e.g. a shorter one for empty answers."""
        ns = key.split(":", 1)[0]
        body = self._fresh(key)
        if body is not None:
            self.stats[f"{ns}:hit"] += 1
            return body
        if key in self._inflight:
            self.stats[f"{ns}:shared"] += 1
            return await asyncio.shield(self._inflight[key])

        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._inflight[key] = fut
        try:
            body = await fetch()
        except BaseException as exc:
            fut.set_exception(exc)
            fut.exception()  # joined callers re-raise it; nobody else should get an "unretrieved" warning
            raise
        finally:
            self._inflight.pop(key, None)
        self.stats[f"{ns}:miss"] += 1
        life = ttl_for(body) if ttl_for else ttl
        if life > 0:
            self.store.cache_put(key, json.dumps({"ttl": life, "body": body}))
        fut.set_result(body)
        return body

    def summary(self) -> dict:
        out: dict[str, dict] = {}
        for k, n in self.stats.items():
            ns, kind = k.rsplit(":", 1)
            out.setdefault(ns, {"hit": 0, "shared": 0, "miss": 0})[kind] = n
        return out
