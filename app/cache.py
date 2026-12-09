"""Response cache for external APIs: persistent (SQLite), per-response TTL, and identical in-flight requests share one call."""
from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import logging
import time
from collections import Counter
from typing import Awaitable, Callable, Protocol

log = logging.getLogger(__name__)

# How long past its TTL an answer may stand in when the API fails (down, rate limited, out of credits).
MAX_STALE = 48 * 3600

# Set per request by callers that want to tell the user "prices from 14:20": collects the ages of stale answers used.
stale_used: contextvars.ContextVar[list[float] | None] = contextvars.ContextVar("stale_used", default=None)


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

    def _read(self, key: str) -> tuple[float, float, dict] | None:
        """(created, ttl, body) of a stored answer, fresh or not."""
        row = self.store.cache_read(key)
        if not row:
            return None
        created, raw = row
        try:
            env = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(env, dict) or "ttl" not in env:
            return None
        return created, env["ttl"], env["body"]

    def _fresh(self, key: str) -> dict | None:
        got = self._read(key)
        if not got or self.clock() - got[0] > got[1]:
            return None
        return got[2]

    def _stale(self, key: str) -> tuple[float, dict] | None:
        """An expired answer still young enough to show when the API is failing: (created, body)."""
        got = self._read(key)
        if not got or self.clock() - got[0] > got[1] + MAX_STALE:
            return None
        return got[0], got[2]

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
        except Exception as exc:
            stale = self._stale(key)
            if stale is None:
                fut.set_exception(exc)
                fut.exception()  # joined callers re-raise it; nobody else should get an "unretrieved" warning
                raise
            # Yesterday's prices beat an error page; the caller can say how old they are.
            created, body = stale
            self.stats[f"{ns}:stale"] += 1
            log.info("%s failed (%s); serving the answer from %.0f min ago", ns, exc.__class__.__name__,
                     (self.clock() - created) / 60)
            marks = stale_used.get()
            if marks is not None:
                marks.append(created)
            fut.set_result(body)
            return body
        except BaseException as exc:
            fut.set_exception(exc)
            fut.exception()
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
            out.setdefault(ns, {"hit": 0, "shared": 0, "miss": 0, "stale": 0})[kind] = n
        return out
