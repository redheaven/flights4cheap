"""Telegram bot: users link their chat by pressing Start on a one-time deep link from their profile."""
from __future__ import annotations

import asyncio
import logging
from datetime import date

import httpx

from app.auth.store import AuthStore
from app.db import Repository
from app.i18n import day_month, tr, using
from app.journal import record_outcome

log = logging.getLogger(__name__)


def start_token(update: dict) -> tuple[str, str] | None:
    """Pure: (chat_id, token) from a '/start <token>' message, else None."""
    msg = update.get("message") or {}
    text = (msg.get("text") or "").strip()
    chat = msg.get("chat") or {}
    if not text.startswith("/start") or "id" not in chat:
        return None
    parts = text.split(maxsplit=1)
    return (str(chat["id"]), parts[1].strip()) if len(parts) == 2 else None


class TelegramBot:
    def __init__(self, token: str, client: httpx.AsyncClient, auth: AuthStore, repo: Repository, places=None):
        self._api = f"https://api.telegram.org/bot{token}"
        self._client = client
        self._auth = auth
        self._repo = repo
        self._places = places
        self.username = ""

    async def _call(self, method: str, **params) -> dict:
        try:
            resp = await self._client.post(f"{self._api}/{method}", json=params, timeout=params.get("timeout", 10) + 10)
            return resp.json() if resp.status_code == 200 else {}
        except (httpx.HTTPError, ValueError):
            # The URL holds the bot token, so log only the error type.
            return {}

    async def init(self) -> None:
        me = await self._call("getMe")
        self.username = (me.get("result") or {}).get("username", "")

    def link_url(self, user_id: int) -> str:
        return f"https://t.me/{self.username}?start={self._auth.telegram_link_token(user_id)}" if self.username else ""

    async def ask_pending(self) -> int:
        """Ask once, per finished saved route, whether the user actually went."""
        asked = 0
        for p in self._repo.plans_awaiting_answer():
            if p.get("asked_at"):
                continue
            profile = self._repo.get_profile(p["user_id"])
            if not profile.telegram_chat_id:
                continue
            req = p["request"]
            when = day_month(date.fromisoformat(req["depart"])) + (f" – {day_month(date.fromisoformat(req['return_date']))}" if req.get("return_date") else "")
            with using(profile.lang):
                text = tr("✈️ Ты ездил по маршруту «{name}» ({when})? Запишу в статистику.", name=p["name"], when=when)
                buttons = [[{"text": "✅ " + tr("Да, ездил"), "callback_data": f"trip:{p['id']}:y"},
                            {"text": "❌ " + tr("Нет"), "callback_data": f"trip:{p['id']}:n"}]]
            await self._call("sendMessage", chat_id=profile.telegram_chat_id, text=text,
                             reply_markup={"inline_keyboard": buttons})
            self._repo.mark_plan_asked(p["id"])
            asked += 1
        return asked

    async def handle_callback(self, cq: dict) -> None:
        data = cq.get("data") or ""
        chat = str(((cq.get("message") or {}).get("chat") or {}).get("id", ""))
        parts = data.split(":")
        if len(parts) != 3 or parts[0] != "trip" or not parts[1].isdigit():
            return
        plan = self._repo.get_plan_any(int(parts[1]))
        if not plan:
            return
        profile = self._repo.get_profile(plan["user_id"])
        if profile.telegram_chat_id != chat:  # only the route's owner can answer
            return
        taken = parts[2] == "y"
        if plan.get("outcome") is None:
            record_outcome(self._repo, self._places, plan, taken)
        with using(profile.lang):
            reply = tr("✅ Записал в статистику. Хорошей дороги!") if taken else tr("Понял, не считаю эту поездку.")
        await self._call("answerCallbackQuery", callback_query_id=cq.get("id"))
        await self._call("editMessageText", chat_id=chat, message_id=(cq.get("message") or {}).get("message_id"),
                         text=f"{plan['name']}\n{reply}")

    async def ask_loop(self) -> None:
        while True:
            try:
                await self.ask_pending()
            except Exception:  # never let a bad row stop future questions
                log.exception("asking about finished trips failed")
            await asyncio.sleep(3600)

    async def handle(self, update: dict) -> None:
        if update.get("callback_query"):
            await self.handle_callback(update["callback_query"])
            return
        got = start_token(update)
        if not got:
            return
        chat_id, token = got
        user_id = self._auth.pop_telegram_link(token)
        if user_id is None:
            await self._call("sendMessage", chat_id=chat_id, text="⚠️ " + tr("Ссылка устарела. Открой профиль F4C и нажми «Подключить Telegram» ещё раз."))
            return
        profile = self._repo.get_profile(user_id)
        self._repo.save_profile(user_id, profile.model_copy(update={"telegram_chat_id": chat_id,
                                                                    "channels": sorted(set(profile.channels) | {"telegram"})}))
        with using(profile.lang):
            await self._call("sendMessage", chat_id=chat_id, parse_mode="HTML",
                             text=tr("✅ <b>F4C</b> на связи. Ежедневный отчёт будет приходить сюда."))

    async def poll(self) -> None:
        """Long-poll getUpdates: /start deep links and answers to trip questions."""
        offset = 0
        while True:
            body = await self._call("getUpdates", offset=offset, timeout=50, allowed_updates=["message", "callback_query"])
            for upd in body.get("result") or []:
                offset = max(offset, upd["update_id"] + 1)
                try:
                    await self.handle(upd)
                except Exception:  # one bad update must not stop the bot
                    log.exception("telegram update failed")
            if not body:
                await asyncio.sleep(5)
