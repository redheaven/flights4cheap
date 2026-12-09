"""Settings from the environment; secrets come from files (Docker secrets) so they stay out of `docker inspect`."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path

SECRETS_DIR = Path(os.environ.get("SECRETS_DIR", "/run/secrets"))


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def secret(name: str) -> str:
    """NAME_FILE, then /run/secrets/<name>, then plain NAME (handy for local runs and tests)."""
    path = _env(f"{name}_FILE")
    candidates = [Path(path)] if path else []
    candidates.append(SECRETS_DIR / name.lower())
    for p in candidates:
        try:
            if p.is_file():
                return p.read_text().strip()
        except OSError:
            continue
    return _env(name)


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(_env("DATA_DIR", "/data")))
    backup_dir: Path = field(default_factory=lambda: Path(_env("BACKUP_DIR", "/backups")))
    backup_keep: int = field(default_factory=lambda: int(_env("BACKUP_KEEP", "14")))  # daily copies kept
    timezone: str = field(default_factory=lambda: _env("TZ", "America/Winnipeg"))
    report_time: time = field(default_factory=lambda: time.fromisoformat(_env("REPORT_TIME", "08:00")))
    public_url: str = field(default_factory=lambda: _env("PUBLIC_URL", "http://localhost:8080").rstrip("/"))
    demo_mode: bool = field(default_factory=lambda: _env("DEMO_MODE").lower() in ("1", "true", "yes"))
    trust_proxy: bool = field(default_factory=lambda: _env("TRUST_PROXY", "1").lower() in ("1", "true", "yes"))
    serpapi_daily_limit: int = field(default_factory=lambda: int(_env("SERPAPI_DAILY_LIMIT_PER_USER", "25")))
    # How long API answers are reused. Reports run daily, so keep these under 24h.
    travelpayouts_cache_hours: float = field(default_factory=lambda: float(_env("TRAVELPAYOUTS_CACHE_HOURS", "3")))
    flights_cache_hours: float = field(default_factory=lambda: float(_env("GOOGLE_FLIGHTS_CACHE_HOURS", "6")))
    hotels_cache_hours: float = field(default_factory=lambda: float(_env("GOOGLE_HOTELS_CACHE_HOURS", "12")))

    travelpayouts_token: str = field(default_factory=lambda: secret("TRAVELPAYOUTS_TOKEN"))
    travelpayouts_market: str = field(default_factory=lambda: _env("TRAVELPAYOUTS_MARKET"))
    serpapi_key: str = field(default_factory=lambda: secret("SERPAPI_KEY"))

    telegram_bot_token: str = field(default_factory=lambda: secret("TELEGRAM_BOT_TOKEN"))
    # Optional: the admin's own chat, used only until they link Telegram from their profile.
    telegram_chat_id: str = field(default_factory=lambda: _env("TELEGRAM_CHAT_ID"))

    smtp_host: str = field(default_factory=lambda: _env("SMTP_HOST"))
    smtp_port: int = field(default_factory=lambda: int(_env("SMTP_PORT", "587")))
    smtp_user: str = field(default_factory=lambda: _env("SMTP_USER"))
    smtp_password: str = field(default_factory=lambda: secret("SMTP_PASSWORD"))
    email_from: str = field(default_factory=lambda: _env("EMAIL_FROM"))

    google_client_id: str = field(default_factory=lambda: _env("GOOGLE_CLIENT_ID"))
    google_client_secret: str = field(default_factory=lambda: secret("GOOGLE_CLIENT_SECRET"))
    github_client_id: str = field(default_factory=lambda: _env("GITHUB_CLIENT_ID"))
    github_client_secret: str = field(default_factory=lambda: secret("GITHUB_CLIENT_SECRET"))
    discord_client_id: str = field(default_factory=lambda: _env("DISCORD_CLIENT_ID"))
    discord_client_secret: str = field(default_factory=lambda: secret("DISCORD_CLIENT_SECRET"))

    @property
    def secure_cookies(self) -> bool:
        return self.public_url.startswith("https://")

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token)

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host)

    def oauth(self, provider: str) -> tuple[str, str] | None:
        cid, sec = getattr(self, f"{provider}_client_id", ""), getattr(self, f"{provider}_client_secret", "")
        return (cid, sec) if cid and sec else None
