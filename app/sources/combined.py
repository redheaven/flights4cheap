"""Ask several price sources at once and pool their offers."""
from __future__ import annotations

import asyncio
import logging

from app.models import Offer
from app.sources import PriceSource, SourceError, SourceQuery

log = logging.getLogger(__name__)


class CombinedSource:
    """The first source is the main one: its errors surface. The extras (low-cost airlines) only add fares,
    so when one of them is down the search still works without it."""

    def __init__(self, main: PriceSource, extras: list[PriceSource]):
        self.main = main
        self.extras = extras
        self.name = "+".join([main.name, *(e.name for e in extras)])

    async def fetch(self, query: SourceQuery) -> list[Offer]:
        results = await asyncio.gather(self.main.fetch(query), *(e.fetch(query) for e in self.extras),
                                       return_exceptions=True)
        offers: list[Offer] = []
        main_error = None
        for i, r in enumerate(results):
            if isinstance(r, SourceError):
                if i == 0:
                    main_error = r
                else:
                    log.info("%s: %s", self.extras[i - 1].name, r)
            elif isinstance(r, BaseException):
                raise r
            else:
                offers.extend(r)
        if main_error and not offers:
            raise main_error
        return offers
