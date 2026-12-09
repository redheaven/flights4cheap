"""Daily reports: each user gets theirs at their own report time, in their own timezone and language."""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.auth.store import AuthStore
from app.context import acting_as
from app.db import Repository
from app.i18n import tr, using
from app.models import Profile
from app.notify import deliver
from app.report import build
from app.service import FlightService
from app.sources.fx import FixedRates, Rates

log = logging.getLogger(__name__)


def local_now(now_utc: datetime, tz: str) -> datetime:
    return now_utc.astimezone(ZoneInfo(tz)).replace(tzinfo=None)


def is_due(now_utc: datetime, profile: Profile, last_on: date | None) -> bool:
    """Pure: the user's local clock has passed their report time and today's report hasn't gone out."""
    local = local_now(now_utc, profile.timezone)
    return local.time() >= time.fromisoformat(profile.report_time) and last_on != local.date()


# Run the searches this long before the report, so the report itself is served from the cache and a slow or
# briefly failing API doesn't hold it up; well inside the shortest TTL (Travelpayouts, 3 h).
WARM_AHEAD = timedelta(minutes=45)


def is_warm_time(now_utc: datetime, profile: Profile, last_on: date | None, warmed_on: date | None) -> bool:
    """Pure: within WARM_AHEAD before today's report, which hasn't gone out, and not warmed yet today."""
    local = local_now(now_utc, profile.timezone)
    due = datetime.combine(local.date(), time.fromisoformat(profile.report_time))
    return due - WARM_AHEAD <= local < due and last_on != local.date() and warmed_on != local.date()


class DailyReporter:
    def __init__(self, service: FlightService, repo: Repository, auth: AuthStore, notifiers_for, public_url: str = "",
                 fx: Rates | None = None):
        self.service = service
        self.fx = fx or FixedRates()
        self.repo = repo
        self.auth = auth
        self.notifiers_for = notifiers_for  # (user, profile) -> list[Notifier]
        self.public_url = public_url
        self._locks: dict[int, asyncio.Lock] = {}
        self._warmed: dict[int, date] = {}  # user -> local day the cache was warmed for their report
        self._tasks: set[asyncio.Task] = set()

    async def run_for(self, user_id: int, force_send: bool = False) -> dict:
        user = self.auth.get(user_id)
        if not user or user.disabled:
            return {"report_id": None, "delivered": [], "errors": []}
        profile = self.repo.get_profile(user_id)
        lock = self._locks.setdefault(user_id, asyncio.Lock())
        async with lock:  # a manual run and the scheduled one must not overlap
            with acting_as(user.id, user.is_admin), using(profile.lang):
                now = local_now(datetime.now(timezone.utc), profile.timezone)
                watches = self.repo.list_watches(user_id, active_only=True)
                if not watches:
                    return {"report_id": None, "delivered": [], "errors": [tr("Нет активных подписок")]}
                results = [await self.service.run_watch(w, now) for w in watches]
                report = build(results, self.service.places, now, self.public_url, await self._alt(profile, watches))
                delivered, errors = [], []
                if report.worth_sending or force_send:
                    delivered, errors = await deliver(report, self.notifiers_for(user, profile))
                report_id = self.repo.save_report(user_id, report.title, report.html, report.summary, delivered)
                log.info("report %s for user %s: %s deals, delivered to %s", report_id, user_id,
                         report.summary["deals"], delivered or "nobody")
                return {"report_id": report_id, "delivered": delivered, "errors": errors, "summary": report.summary}

    async def _alt(self, profile, watches) -> tuple[str, dict[str, float]]:
        """Rates from each subscription's currency into the profile's, so foreign prices get an "≈" in kroner etc."""
        curs = {(w.tour.currency if w.kind == "tours" else w.params.currency).lower() for w in watches}
        return profile.currency, {c: await self.fx.rate(c, profile.currency) for c in curs if c != profile.currency}

    async def tick(self, now_utc: datetime | None = None) -> list[int]:
        now_utc = now_utc or datetime.now(timezone.utc)
        sent = []
        for uid in self.repo.users_with_active_watches():
            profile = self.repo.get_profile(uid)
            if not is_due(now_utc, profile, self.repo.last_report_on(uid)):
                continue
            # Mark first: a failing report must not be retried every minute.
            self.repo.mark_reported(uid, local_now(now_utc, profile.timezone).date())
            try:
                await self.run_for(uid)
                sent.append(uid)
            except Exception:  # keep the loop alive for everyone else
                log.exception("daily report failed for user %s", uid)
        return sent

    async def warm(self, user_id: int) -> None:
        """The report's searches without recording anything: fills the cache the report will read."""
        user = self.auth.get(user_id)
        if not user or user.disabled:
            return
        profile = self.repo.get_profile(user_id)
        with acting_as(user.id, user.is_admin), using(profile.lang):
            now = local_now(datetime.now(timezone.utc), profile.timezone)
            for w in self.repo.list_watches(user_id, active_only=True):
                try:
                    await self.service.run_watch(w, now, record=False)
                except Exception:  # warming is best effort; the report runs the search again anyway
                    log.exception("warming watch %s failed", w.id)

    def warm_tick(self, now_utc: datetime | None = None) -> list[int]:
        now_utc = now_utc or datetime.now(timezone.utc)
        started = []
        for uid in self.repo.users_with_active_watches():
            profile = self.repo.get_profile(uid)
            if not is_warm_time(now_utc, profile, self.repo.last_report_on(uid), self._warmed.get(uid)):
                continue
            self._warmed[uid] = local_now(now_utc, profile.timezone).date()
            task = asyncio.create_task(self.warm(uid))  # in the background: other users' reports must not wait
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
            started.append(uid)
        return started

    async def loop(self) -> None:
        while True:
            try:
                self.warm_tick()
                await self.tick()
                self.auth.purge_expired()
            except Exception:
                log.exception("scheduler tick failed")
            await asyncio.sleep(60)
