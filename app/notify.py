"""Notifiers: deliver a built report to Telegram and/or email."""
from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

import httpx

from app.i18n import tr
from app.report import Report

log = logging.getLogger(__name__)


class NotifyError(RuntimeError):
    pass


class Notifier(Protocol):
    name: str

    async def send(self, report: Report) -> None: ...


class TelegramNotifier:
    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str, client: httpx.AsyncClient):
        self._url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self._chat_id = chat_id
        self._client = client

    async def send(self, report: Report) -> None:
        for chunk in report.telegram:
            try:
                resp = await self._client.post(self._url, json={
                    "chat_id": self._chat_id, "text": chunk, "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                })
            except httpx.HTTPError as exc:
                # The URL carries the bot token, so never include the exception text.
                raise NotifyError(tr("Telegram недоступен: {name}", name=exc.__class__.__name__)) from None
            if resp.status_code != 200:
                desc = resp.json().get("description", "") if resp.headers.get("content-type", "").startswith("application/json") else ""
                raise NotifyError(tr("Telegram ответил {code}: {desc}", code=resp.status_code, desc=desc))


class EmailNotifier:
    name = "email"

    def __init__(self, host: str, port: int, user: str, password: str, sender: str, recipients: list[str]):
        self._host, self._port, self._user, self._password = host, port, user, password
        self._sender = sender or user
        self._recipients = recipients

    def _send_sync(self, report: Report) -> None:
        msg = EmailMessage()
        msg["Subject"] = report.title
        msg["From"] = self._sender
        msg["To"] = ", ".join(self._recipients)
        msg.set_content(tr("Откройте письмо в HTML-режиме, чтобы увидеть отчёт."))
        msg.add_alternative(report.html, subtype="html")
        ctx = ssl.create_default_context()
        if self._port == 465:
            server = smtplib.SMTP_SSL(self._host, self._port, context=ctx, timeout=30)
        else:
            server = smtplib.SMTP(self._host, self._port, timeout=30)
            server.starttls(context=ctx)
        with server:
            if self._user:
                server.login(self._user, self._password)
            server.send_message(msg)

    async def send(self, report: Report) -> None:
        try:
            await asyncio.to_thread(self._send_sync, report)
        except (smtplib.SMTPException, OSError) as exc:
            raise NotifyError(tr("Email не отправлен: {err}", err=exc)) from exc


async def deliver(report: Report, notifiers: list[Notifier]) -> tuple[list[str], list[str]]:
    """Send to every notifier; one failing channel doesn't stop the others."""
    delivered, errors = [], []
    for n in notifiers:
        try:
            await n.send(report)
            delivered.append(n.name)
        except NotifyError as exc:
            log.error("%s: %s", n.name, exc)
            errors.append(f"{n.name}: {exc}")
    return delivered, errors
