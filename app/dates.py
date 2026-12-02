"""Pure: which departure/return days are cheapest for a round trip."""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date

from app.models import Offer


def date_matrix(offers: list[Offer]) -> dict:
    """Cheapest offer per (departure day, nights) plus weekday averages and the best combos."""
    cells: dict[tuple[date, int], Offer] = {}
    for o in offers:
        if o.return_at is None or o.nights is None:
            continue
        k = (o.depart_at.date(), o.nights)
        if k not in cells or o.price < cells[k].price:
            cells[k] = o

    by_depart: dict[date, float] = {}
    by_return: dict[date, float] = {}
    for (d, _), o in cells.items():
        by_depart[d] = min(by_depart.get(d, o.price), o.price)
        r = o.return_at.date()
        by_return[r] = min(by_return.get(r, o.price), o.price)

    def weekday_stats(per_day: dict[date, float]) -> list[dict]:
        buckets = defaultdict(list)
        for d, p in per_day.items():
            buckets[d.weekday()].append(p)
        return [{"weekday": wd, "median": statistics.median(buckets[wd]) if buckets[wd] else None,
                 "min": min(buckets[wd]) if buckets[wd] else None, "days": len(buckets[wd])} for wd in range(7)]

    combos = sorted(cells.values(), key=lambda o: o.price)
    return {
        "days": sorted({d for d, _ in cells}),
        "nights": sorted({n for _, n in cells}),
        "cells": cells,
        "depart_weekdays": weekday_stats(by_depart),
        "return_weekdays": weekday_stats(by_return),
        "top": combos[:12],
    }
