"""Pure: turn today's cheapest fares plus history into flagged deals."""
from __future__ import annotations

from app.models import Deal, Offer, PriceStats


def to_deal(offer: Offer, stats: PriceStats, alert_drop_pct: float) -> Deal:
    change = None
    if stats.previous:
        change = (offer.price - stats.previous) / stats.previous * 100
    # A "new low" needs some history, otherwise every first run would be all lows.
    new_low = stats.samples >= 2 and stats.lowest is not None and offer.price < stats.lowest
    big_drop = change is not None and alert_drop_pct > 0 and change <= -alert_drop_pct
    return Deal(offer=offer, stats=stats, change_pct=change, new_low=new_low, big_drop=big_drop)


def rank(deals: list[Deal], top_n: int) -> list[Deal]:
    """Cheapest first, but flagged deals are never cut off by top_n."""
    ordered = sorted(deals, key=lambda d: d.offer.price)
    top = ordered[:top_n]
    extra = [d for d in ordered[top_n:] if d.flagged]
    return top + extra
