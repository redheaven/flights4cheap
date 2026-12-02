"""Persistence for users, linked identities, sessions, invites, OAuth state and Telegram link tokens."""
from __future__ import annotations

import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.db import Database

SESSION_DAYS = 30
PENDING_MFA_SECONDS = 600
INVITE_DAYS = 14


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class User:
    id: int
    email: str | None
    name: str
    is_admin: bool
    totp_enabled: bool
    has_password: bool
    disabled: bool
    created_at: str


@dataclass(frozen=True)
class Session:
    user: User
    mfa_ok: bool


class AuthStore:
    def __init__(self, db: Database):
        self.db = db

    # --- users -------------------------------------------------------------
    @staticmethod
    def _user(r) -> User:
        return User(id=r["id"], email=r["email"], name=r["name"], is_admin=bool(r["is_admin"]),
                    totp_enabled=bool(r["totp_enabled"]), has_password=bool(r["password_hash"]),
                    disabled=bool(r["disabled"]), created_at=r["created_at"])

    def count_users(self) -> int:
        return self.db.one("SELECT COUNT(*) AS n FROM users")["n"]

    def get(self, user_id: int) -> User | None:
        r = self.db.one("SELECT * FROM users WHERE id = ?", (user_id,))
        return self._user(r) if r else None

    def by_email(self, email: str) -> User | None:
        r = self.db.one("SELECT * FROM users WHERE email = ?", (email.strip(),))
        return self._user(r) if r else None

    def password_hash(self, user_id: int) -> str | None:
        r = self.db.one("SELECT password_hash FROM users WHERE id = ?", (user_id,))
        return r["password_hash"] if r else None

    def create_user(self, email: str | None, name: str, password_hash: str | None, is_admin: bool) -> User:
        cur = self.db.run(
            "INSERT INTO users(email, name, password_hash, is_admin, created_at) VALUES (?, ?, ?, ?, ?)",
            (email.strip() if email else None, name.strip(), password_hash, int(is_admin), datetime.now().isoformat(timespec="seconds")),
        )
        return self.get(cur.lastrowid)  # type: ignore[return-value]

    def list_users(self) -> list[User]:
        return [self._user(r) for r in self.db.query("SELECT * FROM users ORDER BY id")]

    def set_password(self, user_id: int, password_hash: str) -> None:
        self.db.run("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))

    def set_name(self, user_id: int, name: str) -> None:
        self.db.run("UPDATE users SET name = ? WHERE id = ?", (name.strip(), user_id))

    def set_disabled(self, user_id: int, disabled: bool) -> None:
        self.db.run("UPDATE users SET disabled = ? WHERE id = ?", (int(disabled), user_id))
        if disabled:
            self.db.run("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    # --- TOTP --------------------------------------------------------------
    def totp_secret(self, user_id: int) -> str | None:
        r = self.db.one("SELECT totp_secret FROM users WHERE id = ?", (user_id,))
        return r["totp_secret"] if r else None

    def set_totp(self, user_id: int, secret: str | None, enabled: bool, recovery: list[str] | None = None) -> None:
        codes = json.dumps([_hash(c) for c in recovery or []])
        self.db.run("UPDATE users SET totp_secret = ?, totp_enabled = ?, recovery_codes = ? WHERE id = ?",
                    (secret, int(enabled), codes, user_id))

    def use_recovery_code(self, user_id: int, code: str) -> bool:
        r = self.db.one("SELECT recovery_codes FROM users WHERE id = ?", (user_id,))
        codes = json.loads(r["recovery_codes"]) if r else []
        h = _hash(code.strip().lower())
        if h not in codes:
            return False
        codes.remove(h)
        self.db.run("UPDATE users SET recovery_codes = ? WHERE id = ?", (json.dumps(codes), user_id))
        return True

    # --- linked identities (Google, GitHub, Discord) -------------------------
    def user_by_identity(self, provider: str, subject: str) -> User | None:
        r = self.db.one("SELECT u.* FROM identities i JOIN users u ON u.id = i.user_id WHERE i.provider = ? AND i.subject = ?",
                        (provider, subject))
        return self._user(r) if r else None

    def link_identity(self, user_id: int, provider: str, subject: str, email: str | None) -> None:
        self.db.run("INSERT OR REPLACE INTO identities(provider, subject, user_id, email) VALUES (?, ?, ?, ?)",
                    (provider, subject, user_id, email))

    def identities(self, user_id: int) -> list[dict]:
        return [{"provider": r["provider"], "email": r["email"]}
                for r in self.db.query("SELECT provider, email FROM identities WHERE user_id = ? ORDER BY provider", (user_id,))]

    def unlink_identity(self, user_id: int, provider: str) -> None:
        self.db.run("DELETE FROM identities WHERE user_id = ? AND provider = ?", (user_id, provider))

    # --- sessions ----------------------------------------------------------
    def create_session(self, user_id: int, mfa_ok: bool, ip: str, user_agent: str) -> str:
        token = secrets.token_urlsafe(32)
        now = time.time()
        # A session waiting for the second factor lives only a few minutes.
        ttl = SESSION_DAYS * 86400 if mfa_ok else PENDING_MFA_SECONDS
        self.db.run("INSERT INTO sessions(token_hash, user_id, mfa_ok, created_at, expires_at, ip, user_agent)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)", (_hash(token), user_id, int(mfa_ok), now, now + ttl, ip, user_agent[:200]))
        return token

    def session(self, token: str) -> Session | None:
        if not token:
            return None
        r = self.db.one("SELECT s.mfa_ok, s.expires_at, u.* FROM sessions s JOIN users u ON u.id = s.user_id"
                        " WHERE s.token_hash = ?", (_hash(token),))
        if not r or r["expires_at"] < time.time() or r["disabled"]:
            return None
        return Session(user=self._user(r), mfa_ok=bool(r["mfa_ok"]))

    def complete_mfa(self, token: str) -> None:
        self.db.run("UPDATE sessions SET mfa_ok = 1, expires_at = ? WHERE token_hash = ?",
                    (time.time() + SESSION_DAYS * 86400, _hash(token)))

    def delete_session(self, token: str) -> None:
        self.db.run("DELETE FROM sessions WHERE token_hash = ?", (_hash(token),))

    def delete_other_sessions(self, user_id: int, keep_token: str) -> None:
        self.db.run("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (user_id, _hash(keep_token)))

    def purge_expired(self) -> None:
        now = time.time()
        self.db.run("DELETE FROM sessions WHERE expires_at < ?", (now,))
        self.db.run("DELETE FROM oauth_states WHERE created_at < ?", (now - 900,))
        self.db.run("DELETE FROM telegram_links WHERE created_at < ?", (now - 3600,))

    # --- invites -----------------------------------------------------------
    def create_invite(self, created_by: int | None, note: str = "", is_admin: bool = False) -> str:
        code = secrets.token_urlsafe(18)
        now = datetime.now()
        self.db.run("INSERT INTO invites(code_hash, note, is_admin, created_by, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (_hash(code), note.strip()[:80], int(is_admin), created_by, now.isoformat(timespec="seconds"),
                     (now + timedelta(days=INVITE_DAYS)).isoformat(timespec="seconds")))
        return code

    def check_invite(self, code: str) -> dict | None:
        r = self.db.one("SELECT * FROM invites WHERE code_hash = ? AND used_by IS NULL AND expires_at > ?",
                        (_hash(code or ""), datetime.now().isoformat(timespec="seconds")))
        return {"note": r["note"], "is_admin": bool(r["is_admin"])} if r else None

    def use_invite(self, code: str, user_id: int) -> bool:
        cur = self.db.run("UPDATE invites SET used_by = ?, used_at = ? WHERE code_hash = ? AND used_by IS NULL AND expires_at > ?",
                          (user_id, datetime.now().isoformat(timespec="seconds"), _hash(code),
                           datetime.now().isoformat(timespec="seconds")))
        return cur.rowcount == 1

    def list_invites(self) -> list[dict]:
        rows = self.db.query("SELECT i.rowid AS id, i.note, i.is_admin, i.created_at, i.expires_at, i.used_at, u.name AS used_by_name,"
                             " u.email AS used_by_email FROM invites i LEFT JOIN users u ON u.id = i.used_by ORDER BY i.created_at DESC")
        return [dict(r) for r in rows]

    def revoke_invite(self, invite_id: int) -> None:
        self.db.run("DELETE FROM invites WHERE rowid = ? AND used_by IS NULL", (invite_id,))

    # --- OAuth state ---------------------------------------------------------
    def save_oauth_state(self, state: str, provider: str, verifier: str, invite: str | None, link_user_id: int | None) -> None:
        self.db.run("INSERT INTO oauth_states(state, provider, verifier, invite, link_user_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (state, provider, verifier, invite, link_user_id, time.time()))

    def pop_oauth_state(self, state: str) -> dict | None:
        r = self.db.one("SELECT * FROM oauth_states WHERE state = ? AND created_at > ?", (state or "", time.time() - 900))
        self.db.run("DELETE FROM oauth_states WHERE state = ?", (state or "",))
        return dict(r) if r else None

    # --- Telegram link tokens -------------------------------------------------
    def telegram_link_token(self, user_id: int) -> str:
        token = secrets.token_urlsafe(16)
        self.db.run("INSERT INTO telegram_links(token, user_id, created_at) VALUES (?, ?, ?)", (token, user_id, time.time()))
        return token

    def pop_telegram_link(self, token: str) -> int | None:
        r = self.db.one("SELECT user_id FROM telegram_links WHERE token = ? AND created_at > ?", (token, time.time() - 3600))
        self.db.run("DELETE FROM telegram_links WHERE token = ?", (token,))
        return r["user_id"] if r else None
