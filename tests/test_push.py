import asyncio
import base64
import json
import stat
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import push
from app.db import Database, Repository
from app.push import PushNotifier, load_or_create_key, public_key, push_payload
from app.report import Report
from tests.test_api import app_env, register  # noqa: F401  (fixture)


def test_key_is_made_once_and_kept_private(tmp_path):
    path = tmp_path / "vapid_private.pem"
    v = load_or_create_key(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    raw = base64.urlsafe_b64decode(public_key(v) + "=")
    assert len(raw) == 65 and raw[0] == 4  # an uncompressed P-256 point, as browsers expect
    assert public_key(load_or_create_key(path)) == public_key(v)  # same key after a restart


def test_payload_is_the_title_and_the_first_lines():
    r = Report(title="Утренний отчёт", html="", telegram=["✈️ <b>F4C</b>\n\n<b>Канкун</b> — C$450\nЛиссабон — C$610"], summary={}, worth_sending=True)
    assert push_payload(r, "https://x/#/reports") == {"title": "Утренний отчёт", "body": "Канкун — C$450 · Лиссабон — C$610",
                                                      "url": "https://x/#/reports"}


def test_devices_that_unsubscribed_are_forgotten(tmp_path, monkeypatch):
    repo = Repository(Database(tmp_path / "t.db"))
    uid = repo.db.run("INSERT INTO users(email, created_at, is_admin) VALUES ('a@x', '2026-01-01', 0)").lastrowid
    alive = {"endpoint": "https://push.example/alive", "keys": {"p256dh": "k", "auth": "a"}}
    gone = {"endpoint": "https://push.example/gone", "keys": {"p256dh": "k", "auth": "a"}}
    repo.add_push_subscription(uid, alive)
    repo.add_push_subscription(uid, gone)
    sent = []

    def fake_webpush(subscription_info, data, **kw):
        if subscription_info["endpoint"].endswith("gone"):
            raise push.WebPushException("gone", response=SimpleNamespace(status_code=410))
        sent.append(json.loads(data))
    monkeypatch.setattr(push, "webpush", fake_webpush)
    n = PushNotifier(load_or_create_key(tmp_path / "k.pem"), "mailto:a@x", repo, uid, "https://x/#/reports")
    asyncio.run(n.send(Report(title="T", html="", telegram=["a\nb"], summary={}, worth_sending=True)))
    assert sent == [{"title": "T", "body": "b", "url": "https://x/#/reports"}]
    assert [s["endpoint"] for s in repo.push_subscriptions(uid)] == ["https://push.example/alive"]


def test_subscribe_api_and_installable_app_files(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "p@example.com")
        assert len(c.get("/api/push/key").json()["key"]) > 80
        sub = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "BPk", "auth": "xyz"}}
        assert c.post("/api/push/subscribe", json=sub).status_code == 204
        assert c.post("/api/push/subscribe", json={**sub, "endpoint": "http://evil"}).status_code == 422
        assert c.post("/api/push/subscribe", json={**sub, "keys": {"auth": "x"}}).status_code == 400
        sw = c.get("/sw.js")
        assert sw.status_code == 200 and "showNotification" in sw.text and sw.headers["content-type"].startswith("text/javascript")
        assert c.get("/manifest.webmanifest").json()["display"] == "standalone"
        assert c.post("/api/push/unsubscribe", json={"endpoint": sub["endpoint"]}).status_code == 204
