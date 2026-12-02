"""Sign-up, sign-in, second factor and account linking. HTTP-free, so it can be tested directly."""
from __future__ import annotations

import io
import logging
import re
import secrets
from dataclasses import dataclass

import httpx
import segno

from app.auth import oauth, totp
from app.auth.passwords import MIN_LENGTH, hash_password, verify_password
from app.auth.ratelimit import RateLimiter
from app.auth.store import AuthStore, User
from app.i18n import tr

log = logging.getLogger(__name__)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(Exception):
    """Shown to the user as is; status is the HTTP code to answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class LoginResult:
    token: str
    user: User
    mfa_required: bool


class AuthService:
    def __init__(self, store: AuthStore, settings, client: httpx.AsyncClient, on_new_user=None):
        self.store = store
        self.settings = settings
        self.client = client
        self.on_new_user = on_new_user or (lambda user: None)
        self.login_by_ip = RateLimiter(20, 900)
        self.login_by_email = RateLimiter(8, 900)
        self.mfa_by_user = RateLimiter(8, 900)

    # --- first run -----------------------------------------------------------
    def bootstrap(self) -> str | None:
        """With no users yet, mint a one-off admin invite and print it to the container log."""
        if self.store.count_users():
            return None
        code = self.store.create_invite(None, note="admin", is_admin=True)
        log.warning("No users yet. Create the admin account: %s/#/register?invite=%s", self.settings.public_url, code)
        return code

    def providers(self) -> list[dict]:
        return [{"name": p.name, "title": p.title} for p in oauth.PROVIDERS.values() if self.settings.oauth(p.name)]

    # --- passwords -----------------------------------------------------------
    def _new_user(self, invite: str, email: str | None, name: str, password_hash: str | None) -> User:
        inv = self.store.check_invite(invite)
        if not inv:
            raise AuthError(tr("Приглашение недействительно или уже использовано"), 403)
        if email and self.store.by_email(email):
            raise AuthError(tr("Этот email уже зарегистрирован"), 409)
        user = self.store.create_user(email, name or (email or "").split("@")[0], password_hash, inv["is_admin"])
        if not self.store.use_invite(invite, user.id):
            raise AuthError(tr("Приглашение недействительно или уже использовано"), 403)
        self.on_new_user(user)
        return user

    def register(self, invite: str, email: str, password: str, name: str, ip: str, ua: str) -> LoginResult:
        email = email.strip()
        if not EMAIL_RE.match(email):
            raise AuthError(tr("Проверь email"))
        if len(password) < MIN_LENGTH:
            raise AuthError(tr("Пароль должен быть не короче {n} символов", n=MIN_LENGTH))
        user = self._new_user(invite, email, name, hash_password(password))
        return LoginResult(self.store.create_session(user.id, True, ip, ua), user, False)

    def login(self, email: str, password: str, ip: str, ua: str) -> LoginResult:
        if not self.login_by_ip.hit(ip) or not self.login_by_email.hit(email.strip().lower()):
            raise AuthError(tr("Слишком много попыток. Подожди 15 минут."), 429)
        user = self.store.by_email(email)
        ok = verify_password(password, self.store.password_hash(user.id) if user else None)
        if not user or not ok or user.disabled:
            raise AuthError(tr("Неверный email или пароль"), 401)
        return self._start_session(user, ip, ua)

    def _start_session(self, user: User, ip: str, ua: str) -> LoginResult:
        token = self.store.create_session(user.id, not user.totp_enabled, ip, ua)
        return LoginResult(token, user, user.totp_enabled)

    def change_password(self, user: User, current: str, new: str) -> None:
        if user.has_password and not verify_password(current, self.store.password_hash(user.id)):
            raise AuthError(tr("Текущий пароль неверный"), 401)
        if len(new) < MIN_LENGTH:
            raise AuthError(tr("Пароль должен быть не короче {n} символов", n=MIN_LENGTH))
        self.store.set_password(user.id, hash_password(new))

    # --- second factor -------------------------------------------------------
    def verify_mfa(self, token: str, code: str) -> None:
        sess = self.store.session(token)
        if not sess:
            raise AuthError(tr("Сессия истекла, войди заново"), 401)
        if not self.mfa_by_user.hit(str(sess.user.id)):
            raise AuthError(tr("Слишком много попыток. Подожди 15 минут."), 429)
        secret = self.store.totp_secret(sess.user.id)
        if not (totp.verify(secret or "", code) or self.store.use_recovery_code(sess.user.id, code)):
            raise AuthError(tr("Неверный код"), 401)
        self.store.complete_mfa(token)

    def totp_begin(self, user: User) -> dict:
        secret = totp.new_secret()
        self.store.set_totp(user.id, secret, enabled=False)
        uri = totp.otpauth_uri(secret, user.email or user.name or f"user{user.id}")
        buf = io.BytesIO()
        segno.make(uri, error="m").save(buf, kind="svg", scale=5, border=2, dark="#141b2d", light="#ffffff")
        return {"secret": secret, "uri": uri, "qr_svg": buf.getvalue().decode()}

    def totp_confirm(self, user: User, code: str) -> list[str]:
        secret = self.store.totp_secret(user.id)
        if not secret or not totp.verify(secret, code):
            raise AuthError(tr("Неверный код"), 401)
        codes = totp.recovery_codes()
        self.store.set_totp(user.id, secret, enabled=True, recovery=codes)
        return codes

    def totp_disable(self, user: User, code: str) -> None:
        if not (totp.verify(self.store.totp_secret(user.id) or "", code) or self.store.use_recovery_code(user.id, code)):
            raise AuthError(tr("Неверный код"), 401)
        self.store.set_totp(user.id, None, enabled=False)

    # --- OAuth ---------------------------------------------------------------
    def redirect_uri(self, provider: str) -> str:
        return f"{self.settings.public_url}/auth/{provider}/callback"

    def oauth_start(self, provider: str, invite: str | None, link_user: User | None) -> str:
        p = oauth.PROVIDERS.get(provider)
        creds = self.settings.oauth(provider)
        if not p or not creds:
            raise AuthError(tr("Этот способ входа не настроен"), 404)
        if invite and not self.store.check_invite(invite):
            raise AuthError(tr("Приглашение недействительно или уже использовано"), 403)
        state = secrets.token_urlsafe(24)
        verifier, challenge = oauth.pkce_pair()
        self.store.save_oauth_state(state, provider, verifier, invite, link_user.id if link_user else None)
        return oauth.authorize_url(p, creds[0], self.redirect_uri(provider), state, challenge)

    async def oauth_finish(self, provider: str, code: str, state: str, ip: str, ua: str) -> tuple[LoginResult | None, str]:
        """Returns (login, what_happened); login is None when an account was linked to the current user."""
        saved = self.store.pop_oauth_state(state)
        p = oauth.PROVIDERS.get(provider)
        creds = self.settings.oauth(provider)
        if not saved or saved["provider"] != provider or not p or not creds:
            raise AuthError(tr("Вход не удался, попробуй ещё раз"), 400)
        try:
            ext = await oauth.fetch_user(p, self.client, creds[0], creds[1], self.redirect_uri(provider), code, saved["verifier"])
        except oauth.OAuthError as exc:
            log.warning("oauth %s failed: %s", provider, exc)
            raise AuthError(tr("Вход не удался, попробуй ещё раз"), 400) from None

        existing = self.store.user_by_identity(provider, ext.subject)
        if saved["link_user_id"]:
            if existing and existing.id != saved["link_user_id"]:
                raise AuthError(tr("Этот аккаунт уже привязан к другому пользователю"), 409)
            self.store.link_identity(saved["link_user_id"], provider, ext.subject, ext.email)
            return None, "linked"
        if existing:
            if existing.disabled:
                raise AuthError(tr("Аккаунт отключён"), 403)
            return self._start_session(existing, ip, ua), "login"
        # Same verified email as an existing account: treat it as that person signing in another way.
        if ext.email and ext.email_verified:
            same = self.store.by_email(ext.email)
            if same and not same.disabled:
                self.store.link_identity(same.id, provider, ext.subject, ext.email)
                return self._start_session(same, ip, ua), "login"
        if not saved["invite"]:
            raise AuthError(tr("Регистрация только по приглашению"), 403)
        email = ext.email if ext.email_verified else None
        user = self._new_user(saved["invite"], email, ext.name, None)
        self.store.link_identity(user.id, provider, ext.subject, ext.email)
        return LoginResult(self.store.create_session(user.id, True, ip, ua), user, False), "registered"
