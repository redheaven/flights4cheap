"""OAuth 2.0 authorization-code sign-in for Google, GitHub and Discord (state + PKCE)."""
from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx


class OAuthError(RuntimeError):
    pass


@dataclass(frozen=True)
class Provider:
    name: str
    title: str
    authorize_url: str
    token_url: str
    userinfo_url: str
    scope: str


PROVIDERS = {
    "google": Provider("google", "Google", "https://accounts.google.com/o/oauth2/v2/auth",
                       "https://oauth2.googleapis.com/token", "https://openidconnect.googleapis.com/v1/userinfo",
                       "openid email profile"),
    "github": Provider("github", "GitHub", "https://github.com/login/oauth/authorize",
                       "https://github.com/login/oauth/access_token", "https://api.github.com/user",
                       "read:user user:email"),
    "discord": Provider("discord", "Discord", "https://discord.com/oauth2/authorize",
                        "https://discord.com/api/oauth2/token", "https://discord.com/api/users/@me",
                        "identify email"),
}


@dataclass(frozen=True)
class ExternalUser:
    subject: str
    email: str | None
    email_verified: bool
    name: str


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def authorize_url(p: Provider, client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    params = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": p.scope,
              "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
    if p.name == "google":
        params["prompt"] = "select_account"
    if p.name == "discord":
        params["prompt"] = "none"
    return f"{p.authorize_url}?{urlencode(params)}"


async def fetch_user(p: Provider, client: httpx.AsyncClient, client_id: str, client_secret: str,
                     redirect_uri: str, code: str, verifier: str) -> ExternalUser:
    try:
        tok = await client.post(p.token_url, headers={"Accept": "application/json"}, data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
            "client_id": client_id, "client_secret": client_secret, "code_verifier": verifier,
        })
        access = tok.json().get("access_token") if tok.status_code == 200 else None
        if not access:
            raise OAuthError(f"{p.title}: token exchange failed ({tok.status_code})")
        auth = {"Authorization": f"Bearer {access}", "Accept": "application/json"}
        info = (await client.get(p.userinfo_url, headers=auth)).json()
        if p.name == "google":
            return ExternalUser(str(info["sub"]), info.get("email"), bool(info.get("email_verified")), info.get("name") or "")
        if p.name == "discord":
            return ExternalUser(str(info["id"]), info.get("email"), bool(info.get("verified")),
                                info.get("global_name") or info.get("username") or "")
        # GitHub hides the email unless it's public; the emails endpoint says which one is verified.
        emails = (await client.get("https://api.github.com/user/emails", headers=auth)).json()
        primary = next((e for e in emails if isinstance(e, dict) and e.get("primary")), {}) if isinstance(emails, list) else {}
        return ExternalUser(str(info["id"]), primary.get("email") or info.get("email"), bool(primary.get("verified")),
                            info.get("name") or info.get("login") or "")
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise OAuthError(f"{p.title}: {exc.__class__.__name__}") from None
