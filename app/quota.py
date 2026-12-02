"""Per-user daily cap on paid SerpApi calls, so one account (or a bot behind it) can't drain the plan."""
from __future__ import annotations

from datetime import date

from app.context import current_is_admin, current_user
from app.db import Repository
from app.i18n import tr
from app.sources import SourceError


class SerpApiQuota:
    def __init__(self, repo: Repository, daily_limit: int):
        self.repo = repo
        self.limit = daily_limit

    def spend(self) -> None:
        """Called right before a network call (cache hits are free); raises when today's cap is reached."""
        uid = current_user.get()
        if uid is None:
            return
        today = date.today()
        if not current_is_admin.get() and self.limit and self.repo.serpapi_used(uid, today) >= self.limit:
            raise SourceError(tr("Дневной лимит проверок Google исчерпан ({n}). Завтра снова можно.", n=self.limit))
        self.repo.count_serpapi(uid, today)

    def used_today(self, user_id: int) -> int:
        return self.repo.serpapi_used(user_id, date.today())
