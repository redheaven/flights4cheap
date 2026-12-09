"""Accounts: invites, passwords, 2FA, sessions, OAuth, per-user isolation, Telegram linking, scheduling."""
import time
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.auth import oauth, totp
from app.auth.passwords import hash_password, verify_password
from app.auth.ratelimit import RateLimiter
from app.models import Profile
from app.scheduler import is_due, is_warm_time
from app.telegram_bot import start_token
from tests.test_api import app_env, register, window  # noqa: F401  (fixtures)


# --- pure pieces -------------------------------------------------------------------
def test_password_hash_roundtrip():
    h = hash_password("correct horse battery")
    assert verify_password("correct horse battery", h)
    assert not verify_password("wrong", h)
    assert not verify_password("anything", None)


def test_totp_matches_rfc6238_vector():
    # RFC 6238 SHA-1 test secret "12345678901234567890", T=59s -> 94287082 (8 digits); last 6 digits here.
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert totp.code_at(secret, 59 // 30) == "287082"
    assert totp.verify(secret, "287082", now=59)
    assert not totp.verify(secret, "287082", now=59 + 300)


def test_rate_limiter_window():
    rl = RateLimiter(2, 10)
    assert rl.hit("x", 0) and rl.hit("x", 1) and not rl.hit("x", 2)
    assert rl.hit("x", 12)


def test_report_due_in_users_timezone():
    p = Profile(timezone="Europe/Oslo", report_time="08:00")
    seven_oslo = datetime(2027, 1, 10, 6, 0, tzinfo=timezone.utc)  # 07:00 in Oslo (UTC+1)
    eight_oslo = datetime(2027, 1, 10, 7, 5, tzinfo=timezone.utc)
    assert not is_due(seven_oslo, p, None)
    assert is_due(eight_oslo, p, None)
    assert not is_due(eight_oslo, p, date(2027, 1, 10))


def test_telegram_start_token_parsing():
    assert start_token({"message": {"text": "/start abc123", "chat": {"id": 42}}}) == ("42", "abc123")
    assert start_token({"message": {"text": "/start", "chat": {"id": 42}}}) is None
    assert start_token({"message": {"text": "hello", "chat": {"id": 42}}}) is None


def test_profile_rejects_unknown_timezone():
    with pytest.raises(ValueError):
        Profile(timezone="Mars/Olympus")


# --- through the API -----------------------------------------------------------------
def test_everything_needs_a_session(app_env):
    with TestClient(app_env) as c:
        assert c.get("/api/watches").status_code == 401
        assert c.post("/api/search", json={}).status_code == 401
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/auth/providers").status_code == 200


def test_registration_requires_valid_invite(app_env):
    with TestClient(app_env) as c:
        r = c.post("/api/auth/register", json={"invite": "nope", "email": "a@b.co", "password": "correct horse battery"})
        assert r.status_code == 403
        code = app_env.state.store.create_invite(None)
        ok = c.post("/api/auth/register", json={"invite": code, "email": "a@b.co", "password": "correct horse battery"})
        assert ok.status_code == 200
        again = c.post("/api/auth/register", json={"invite": code, "email": "c@d.co", "password": "correct horse battery"})
        assert again.status_code == 403


def test_login_logout_and_wrong_password(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "mom@example.com")
        c.post("/api/auth/logout")
        assert c.get("/api/watches").status_code == 401
        assert c.post("/api/auth/login", json={"email": "mom@example.com", "password": "nope nope nope"}).status_code == 401
        assert c.post("/api/auth/login", json={"email": "mom@example.com", "password": "correct horse battery"}).json() == {"mfa_required": False}
        assert c.get("/api/watches").status_code == 200


def test_two_factor_flow(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "me@example.com")
        begin = c.post("/api/account/2fa/begin").json()
        assert begin["qr_svg"].startswith("<?xml") or "<svg" in begin["qr_svg"]
        codes = c.post("/api/account/2fa/confirm", json={"code": totp.code_at(begin["secret"], int(time.time() // 30))}).json()["recovery_codes"]
        assert len(codes) == 8
        c.post("/api/auth/logout")
        assert c.post("/api/auth/login", json={"email": "me@example.com", "password": "correct horse battery"}).json()["mfa_required"]
        assert c.get("/api/watches").status_code == 401  # half-signed-in
        assert c.post("/api/auth/2fa", json={"code": "000000"}).status_code == 401
        assert c.post("/api/auth/2fa", json={"code": codes[0]}).status_code == 200  # recovery code works once
        assert c.get("/api/watches").status_code == 200


def test_users_only_see_their_own_data(app_env):
    with TestClient(app_env) as admin, TestClient(app_env) as mom:
        register(admin, app_env, "admin@example.com", admin=True)
        register(mom, app_env, "mom@example.com")
        w = admin.post("/api/watches", json={"name": "Mine", "params": window()}).json()
        assert mom.get("/api/watches").json() == []
        assert mom.get(f"/api/watches/{w['id']}").status_code == 404
        assert mom.delete(f"/api/watches/{w['id']}").status_code == 404
        assert mom.get("/api/admin/users").status_code == 403
        assert len(admin.get("/api/admin/users").json()) == 2
        mom.put("/api/profile", json={"home": "TRD", "timezone": "Europe/Oslo", "lang": "uk"})
        assert admin.get("/api/profile").json()["home"] == "YWG"


def test_admin_invites_and_disable(app_env):
    with TestClient(app_env) as admin, TestClient(app_env) as mom:
        register(admin, app_env, "admin@example.com", admin=True)
        inv = admin.post("/api/admin/invites", json={"note": "Мама"}).json()
        assert "#/register?invite=" in inv["url"]
        assert mom.get(f"/api/auth/invite?code={inv['code']}").json() == {"valid": True, "note": "Мама"}
        mom.post("/api/auth/register", json={"invite": inv["code"], "email": "mom@example.com", "password": "correct horse battery"})
        mom_id = next(u["id"] for u in admin.get("/api/admin/users").json() if u["email"] == "mom@example.com")
        admin.post(f"/api/admin/users/{mom_id}/disable", json={"disabled": True})
        assert mom.get("/api/watches").status_code == 401


def test_cross_site_post_is_rejected(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "me@example.com")
        r = c.post("/api/watches", json={"name": "x", "params": window()}, headers={"Origin": "https://evil.example"})
        assert r.status_code == 403


def test_serpapi_daily_quota_per_user(app_env, monkeypatch):
    monkeypatch.setenv("SERPAPI_DAILY_LIMIT_PER_USER", "1")
    with TestClient(app_env) as c:
        register(c, app_env, "me@example.com")
        quota = app_env.state.quota
        from app.context import acting_as
        from app.sources import SourceError
        uid = c.get("/api/auth/me").json()["user"]["id"]
        with acting_as(uid):
            quota.spend()
            with pytest.raises(SourceError):
                quota.spend()


def test_oauth_registers_with_invite_and_links_by_identity(app_env, monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "id")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "secret")

    async def fake_fetch(p, client, cid, secret, redirect, code, verifier):
        assert verifier and redirect.endswith("/auth/github/callback")
        return oauth.ExternalUser(subject="gh-1", email="dev@example.com", email_verified=True, name="Dev")

    monkeypatch.setattr("app.auth.oauth.fetch_user", fake_fetch)
    with TestClient(app_env, follow_redirects=False) as c:
        assert [p["name"] for p in c.get("/api/auth/providers").json()] == ["github"]
        code = app_env.state.store.create_invite(None)
        start = c.get(f"/auth/github/start?invite={code}")
        assert start.status_code == 302 and "code_challenge=" in start.headers["location"]
        state = start.headers["location"].split("state=")[1].split("&")[0]
        done = c.get(f"/auth/github/callback?code=abc&state={state}")
        assert done.status_code == 302 and "welcome" in done.headers["location"]
        assert c.get("/api/auth/me").json()["user"]["email"] == "dev@example.com"
        # Second sign-in: same GitHub identity, no invite needed.
        c.post("/api/auth/logout")
        state2 = c.get("/auth/github/start").headers["location"].split("state=")[1].split("&")[0]
        assert c.get(f"/auth/github/callback?code=abc&state={state2}").headers["location"].endswith("#/search")
        # A replayed state is rejected.
        assert "error" in c.get(f"/auth/github/callback?code=abc&state={state2}").headers["location"]


def test_oauth_without_invite_cannot_register(app_env, monkeypatch):
    monkeypatch.setenv("DISCORD_CLIENT_ID", "id")
    monkeypatch.setenv("DISCORD_CLIENT_SECRET", "secret")

    async def fake_fetch(*a, **k):
        return oauth.ExternalUser(subject="d-1", email="stranger@example.com", email_verified=True, name="S")

    monkeypatch.setattr("app.auth.oauth.fetch_user", fake_fetch)
    with TestClient(app_env, follow_redirects=False) as c:
        state = c.get("/auth/discord/start").headers["location"].split("state=")[1].split("&")[0]
        assert "error" in c.get(f"/auth/discord/callback?code=x&state={state}").headers["location"]
        assert c.get("/api/watches").status_code == 401


def test_first_admin_adopts_single_user_data(app_env):
    with TestClient(app_env) as c:
        app_env.state.repo.db.run("INSERT INTO watches(name, active, config, created_at) VALUES ('old', 1, ?, ?)",
                                  ('{"params": {}, "top_n": 10}', datetime.now().isoformat()))
        register(c, app_env, "admin@example.com", admin=True)
        assert [w["name"] for w in c.get("/api/watches").json()] == ["old"]


def test_telegram_link_sets_chat_id(app_env):
    with TestClient(app_env) as c:
        register(c, app_env, "mom@example.com")
        uid = c.get("/api/auth/me").json()["user"]["id"]
        from app.telegram_bot import TelegramBot
        bot = TelegramBot("t", None, app_env.state.store, app_env.state.repo)
        sent = []

        async def fake_call(method, **params):
            sent.append((method, params))
            return {}
        bot._call = fake_call
        token = app_env.state.store.telegram_link_token(uid)
        import asyncio
        asyncio.run(bot.handle({"message": {"text": f"/start {token}", "chat": {"id": 777}}}))
        assert c.get("/api/profile").json()["telegram_chat_id"] == "777"
        asyncio.run(bot.handle({"message": {"text": f"/start {token}", "chat": {"id": 888}}}))  # token is single-use
        assert c.get("/api/profile").json()["telegram_chat_id"] == "777"
        assert sent[-1][0] == "sendMessage"


def test_secrets_are_read_from_files(tmp_path, monkeypatch):
    from app import config
    (tmp_path / "serpapi_key").write_text("from-file\n")
    monkeypatch.setattr(config, "SECRETS_DIR", tmp_path)
    monkeypatch.setenv("SERPAPI_KEY", "from-env")
    assert config.secret("SERPAPI_KEY") == "from-file"
    (tmp_path / "custom").write_text("x")
    monkeypatch.setenv("TRAVELPAYOUTS_TOKEN_FILE", str(tmp_path / "custom"))
    assert config.secret("TRAVELPAYOUTS_TOKEN") == "x"


def test_cache_is_warmed_once_shortly_before_the_report():
    from datetime import date, datetime, timezone
    p = Profile(report_time="08:00", timezone="Europe/Oslo")
    at = lambda h, m: datetime(2027, 1, 10, h - 1, m, tzinfo=timezone.utc)  # Oslo is UTC+1 in January  # noqa: E731
    assert not is_warm_time(at(7, 0), p, None, None)            # too early
    assert is_warm_time(at(7, 20), p, None, None)               # 40 min before
    assert not is_warm_time(at(7, 20), p, None, date(2027, 1, 10))  # already warmed today
    assert not is_warm_time(at(8, 5), p, None, None)            # the report's own time: no point any more
    assert not is_warm_time(at(7, 20), p, date(2027, 1, 10), None)  # report already sent


def test_warm_tick_runs_the_watches_once_without_recording():
    import asyncio
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.scheduler import DailyReporter

    runs = []

    class Service:
        async def run_watch(self, w, now, record=True):
            runs.append((w, record))

    class Repo:
        def users_with_active_watches(self): return [7]
        def get_profile(self, uid): return Profile(report_time="08:00", timezone="Europe/Oslo")
        def last_report_on(self, uid): return None
        def list_watches(self, uid, active_only=False): return ["trd-gdn", "trd-krk"]

    auth = SimpleNamespace(get=lambda uid: SimpleNamespace(id=uid, is_admin=False, disabled=False))
    r = DailyReporter(Service(), Repo(), auth, lambda u, p: [])
    at = datetime(2027, 1, 10, 6, 30, tzinfo=timezone.utc)  # 07:30 in Oslo

    async def run():
        first, second = r.warm_tick(at), r.warm_tick(at)
        await asyncio.gather(*r._tasks)
        return first, second
    assert asyncio.run(run()) == ([7], []) and runs == [("trd-gdn", False), ("trd-krk", False)]
