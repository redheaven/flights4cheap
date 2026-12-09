"""Web Push: reports and price alerts as phone or browser notifications, next to Telegram and email.

The VAPID key pair identifies this server to browser push services. It is made on first start and kept in the
data folder (owner-only file), so subscriptions survive restarts; losing it only means devices subscribe again."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid
from pywebpush import WebPushException, webpush

from app.report import Report

log = logging.getLogger(__name__)


def load_or_create_key(path: Path) -> Vapid:
    if path.exists():
        return Vapid.from_file(str(path))
    v = Vapid()
    v.generate_keys()
    # Created owner-only from the start: the private key signs every push this server sends.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(v.private_pem())
    return v


def public_key(v: Vapid) -> str:
    """The application server key browsers ask for: the raw P-256 point, base64url without padding."""
    raw = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def push_payload(report: Report, url: str) -> dict:
    """Title and a short body: the first lines of the Telegram text without its HTML."""
    text = re.sub(r"<[^>]+>", "", report.telegram[0] if report.telegram else "")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    body = " · ".join(lines[1:4])[:180]
    return {"title": report.title, "body": body, "url": url}


class PushNotifier:
    name = "push"

    def __init__(self, vapid: Vapid, contact: str, repo, user_id: int, url: str):
        self._vapid, self._contact = vapid, contact
        self._repo, self._user_id, self._url = repo, user_id, url

    def _send_one(self, sub: dict, data: str) -> bool:
        """False when the browser dropped the subscription (the user uninstalled or revoked it)."""
        try:
            webpush(subscription_info=sub, data=data, vapid_private_key=self._vapid,
                    vapid_claims={"sub": self._contact}, ttl=12 * 3600)
            return True
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                return False
            raise

    async def send(self, report: Report) -> None:
        data = json.dumps(push_payload(report, self._url))
        for sub in self._repo.push_subscriptions(self._user_id):
            try:
                alive = await asyncio.to_thread(self._send_one, sub, data)
            except Exception as exc:  # one dead device must not stop the others
                log.warning("push to a device failed: %s", exc.__class__.__name__)
                continue
            if not alive:
                self._repo.remove_push_subscription(self._user_id, sub["endpoint"])
