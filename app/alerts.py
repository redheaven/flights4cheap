"""Target prices: message the user as soon as a watch's best fare drops to their target, not just at the morning report.

Checks run every few hours on the free sources (fare cache, low-cost airlines), so they cost no Google credits.
One message per drop: repeated only when the price falls further or a day has passed."""
from __future__ import annotations

import asyncio
import html
import logging
from datetime import datetime, timedelta, timezone

from app.context import acting_as
from app.db import Repository
from app.i18n import tr, using
from app.models import Watch
from app.notify import deliver
from app.presenter import money, offer_view
from app.report import Report
from app.service import FlightService
from app.sources import SourceError

log = logging.getLogger(__name__)

CHECK_EVERY = timedelta(hours=3)  # about the fare cache's lifetime: checking more often finds nothing new
REPEAT_AFTER = timedelta(hours=24)  # the same price again tomorrow is worth one more nudge
FURTHER_DROP = 0.03  # or sooner, when it fell another 3 %


def should_alert(best: float | None, target: float | None, last: tuple[float, datetime] | None, now: datetime) -> bool:
    """Pure: the best price reached the target and the user hasn't been told about this price yet."""
    if best is None or target is None or best > target:
        return False
    if last is None:
        return True
    price, at = last
    return best <= price * (1 - FURTHER_DROP) or now - at >= REPEAT_AFTER


def alert_report(watch: Watch, deal: dict, target: float, public_url: str = "") -> Report:
    when = deal["depart_text"] + (f" → {deal['return_text']}" if deal["return_text"] else "")
    details = " · ".join(x for x in (when, deal["stops_text"], deal["airline_name"]) if x)
    target_text = money(target, deal["currency"])
    title = tr("🎯 {name}: {price} (цель {target})", name=watch.name, price=deal["price_text"], target=target_text)
    link = f"{public_url.rstrip('/')}/#/watches/{watch.id}" if public_url else ""
    text = (f"🎯 <b>{html.escape(watch.name)}</b>\n{deal['flag']} <a href=\"{html.escape(deal['book_url'])}\">"
            f"{html.escape(deal['city'])}</a> — <b>{deal['price_text']}</b> "
            + tr("(цель {target})", target=target_text) + f"\n<i>{html.escape(details)}</i>"
            + (f"\n<a href=\"{html.escape(link)}\">{tr('Открыть подписку')}</a>" if link else ""))
    page = (f"<h2>{html.escape(title)}</h2><p>{deal['flag']} <a href=\"{html.escape(deal['book_url'])}\">"
            f"{html.escape(deal['city'])}</a>: <b>{deal['price_text']}</b></p><p>{html.escape(details)}</p>")
    return Report(title=title, html=page, telegram=[text], summary={"deals": 1}, worth_sending=True)


class PriceAlerts:
    def __init__(self, service: FlightService, repo: Repository, auth, notifiers_for, public_url: str = ""):
        self.service, self.repo, self.auth = service, repo, auth
        self.notifiers_for = notifiers_for  # (user, profile) -> list[Notifier]
        self.public_url = public_url

    async def check(self, user, profile, watch: Watch, now: datetime) -> bool:
        """Search once; message the user if the target is met. True when a message went out."""
        target = watch.target_price
        try:
            offers = await self.service.search(watch.params)
        except SourceError as exc:
            log.info("price alert for watch %s skipped: %s", watch.id, exc)
            return False
        finally:
            self.repo.mark_alert_checked(watch.id, now)
        best = min(offers, key=lambda o: o.price, default=None)
        if not should_alert(best.price if best else None, target, self.repo.last_alert(watch.id), now):
            return False
        deal = offer_view(best, self.service.places, watch.params.passengers)
        delivered, errors = await deliver(alert_report(watch, deal, target, self.public_url), self.notifiers_for(user, profile))
        if delivered:
            self.repo.set_alert(watch.id, best.price, now)
        if errors:
            log.warning("price alert for watch %s: %s", watch.id, errors)
        return bool(delivered)

    async def tick(self, now: datetime | None = None) -> int:
        now = now or datetime.now(timezone.utc)
        sent = 0
        for uid in self.repo.users_with_active_watches():
            user = self.auth.get(uid)
            if not user or user.disabled:
                continue
            profile = self.repo.get_profile(uid)
            for w in self.repo.list_watches(uid, active_only=True):
                if w.kind != "flights" or not w.target_price:
                    continue
                checked = self.repo.alert_checked_at(w.id)
                if checked and now - checked < CHECK_EVERY:
                    continue
                with acting_as(user.id, user.is_admin), using(profile.lang):
                    try:
                        sent += await self.check(user, profile, w, now)
                    except Exception:  # one broken watch must not stop the others
                        log.exception("price alert for watch %s failed", w.id)
        return sent

    async def loop(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("price alerts tick failed")
            await asyncio.sleep(300)
