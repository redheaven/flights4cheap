"""Low-cost fares rarely include a real bag; add the airline's typical fee so prices compare honestly.

Fees are typical one-way online prices per passenger (they vary with route and date), so results say "≈".
Full-service airlines are left alone: a cabin bag is included and checked-bag rules differ too much by route."""
from __future__ import annotations

import dataclasses
from typing import Literal

from app.models import Offer
from app.sources.fx import Rates

Bags = Literal["none", "cabin", "checked"]

# airline -> (cabin trolley, one checked bag), currency; on top of the free small personal item.
FEES: dict[str, tuple[float, float, str]] = {
    "FR": (20, 35, "eur"),   # Ryanair: Priority & 2 cabin bags / 20 kg
    "W6": (25, 35, "eur"),   # Wizz Air: Wizz Priority / 20 kg
    "U2": (20, 30, "eur"),   # easyJet: large cabin bag / 15 kg
    "F8": (45, 45, "cad"),   # Flair
    "NK": (55, 50, "usd"),   # Spirit
    "F9": (60, 55, "usd"),   # Frontier
}


def fee_per_leg(airline: str, bags: Bags) -> tuple[float, str] | None:
    row = FEES.get((airline or "").upper())
    if not row or bags == "none":
        return None
    cabin, checked, cur = row
    return (cabin if bags == "cabin" else checked), cur


def _flights(o: Offer) -> list[str]:
    """Airline of every flight a bag has to be paid on."""
    if o.legs:
        return [leg.airline for leg in o.legs]
    return [o.airline] * (2 if o.return_at else 1)


async def with_bag_fees(offers: list[Offer], bags: Bags, fx: Rates, currency: str) -> list[Offer]:
    """Offers with the bag fee folded into the price (per passenger), for low-cost airlines we know."""
    if bags == "none":
        return offers
    rates: dict[str, float] = {}
    out = []
    for o in offers:
        total = 0.0
        for airline in _flights(o):
            fee = fee_per_leg(airline, bags)
            if not fee:
                continue
            amount, cur = fee
            if cur not in rates:
                rates[cur] = 1.0 if cur == currency.lower() else await fx.rate(cur, currency)
            total += amount * rates[cur]
        out.append(dataclasses.replace(o, price=round(o.price + total), bag_fee=round(total)) if total else o)
    return out
