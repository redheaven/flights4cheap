"""SQLite storage: one connection shared by the per-area repositories."""
from __future__ import annotations

import json
import sqlite3
import statistics
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from app.models import Offer, PriceStats, Profile, Watch, WatchIn

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL DEFAULT '',
    password_hash TEXT,
    totp_secret TEXT,
    totp_enabled INTEGER NOT NULL DEFAULT 0,
    recovery_codes TEXT NOT NULL DEFAULT '[]',
    is_admin INTEGER NOT NULL DEFAULT 0,
    disabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS identities (
    provider TEXT NOT NULL,
    subject TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email TEXT,
    PRIMARY KEY (provider, subject)
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mfa_ok INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    ip TEXT,
    user_agent TEXT
);
CREATE TABLE IF NOT EXISTS invites (
    code_hash TEXT PRIMARY KEY,
    note TEXT NOT NULL DEFAULT '',
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_by INTEGER,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_by INTEGER,
    used_at TEXT
);
CREATE TABLE IF NOT EXISTS oauth_states (
    state TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    verifier TEXT NOT NULL,
    invite TEXT,
    link_user_id INTEGER,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_state (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    last_report_on TEXT
);
CREATE TABLE IF NOT EXISTS telegram_links (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    user_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    serpapi INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, day)
);
CREATE TABLE IF NOT EXISTS watches (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    config TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY,
    watch_id INTEGER NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
    run_at TEXT NOT NULL,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    depart_at TEXT NOT NULL,
    return_at TEXT,
    airline TEXT,
    stops INTEGER,
    price REAL NOT NULL,
    currency TEXT NOT NULL,
    link TEXT
);
CREATE INDEX IF NOT EXISTS ix_obs_watch_dest ON observations(watch_id, destination, run_at);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    title TEXT NOT NULL,
    html TEXT NOT NULL,
    summary TEXT NOT NULL,
    delivered TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS saved_plans (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    request TEXT NOT NULL,
    ui TEXT NOT NULL DEFAULT '{}',
    result TEXT NOT NULL,
    created_at TEXT NOT NULL,
    refreshed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trips (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_id INTEGER,
    name TEXT NOT NULL,
    depart TEXT NOT NULL,
    return_date TEXT,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS visited (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    iso2 TEXT NOT NULL,
    PRIMARY KEY (user_id, iso2)
);
CREATE TABLE IF NOT EXISTS avatars (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    mime TEXT NOT NULL,
    data BLOB NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS visited_cities (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    country_code TEXT NOT NULL,
    lat REAL,
    lon REAL,
    PRIMARY KEY (user_id, code)
);
CREATE TABLE IF NOT EXISTS push_subscriptions (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    endpoint TEXT NOT NULL,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, endpoint)
);
CREATE TABLE IF NOT EXISTS watch_alerts (
    watch_id INTEGER PRIMARY KEY REFERENCES watches(id) ON DELETE CASCADE,
    price REAL,
    alerted_at TEXT,
    checked_at TEXT
);
CREATE TABLE IF NOT EXISTS saved_stays (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    check_in TEXT NOT NULL,
    check_out TEXT NOT NULL,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS api_cache (
    key TEXT PRIMARY KEY,
    created_at REAL NOT NULL,
    body TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path | str):
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _columns(self, table: str) -> set[str]:
        return {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}

    def _migrate(self) -> None:
        # Single-user databases predate user_id; rows without an owner go to the first admin.
        for table in ("watches", "reports"):
            if "user_id" not in self._columns(table):
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN user_id INTEGER")
        cols = self._columns("saved_plans")
        for col in ("chosen", "outcome", "asked_at"):
            if col not in cols:
                self.conn.execute(f"ALTER TABLE saved_plans ADD COLUMN {col} TEXT")
        self.conn.commit()

    def query(self, sql: str, args=()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    def one(self, sql: str, args=()) -> sqlite3.Row | None:
        with self.lock:
            return self.conn.execute(sql, args).fetchone()

    def run(self, sql: str, args=()) -> sqlite3.Cursor:
        with self.lock, self.conn:
            return self.conn.execute(sql, args)


class Repository:
    """Watches, price history, reports, profiles and the API cache."""

    def __init__(self, db: Database):
        self.db = db

    # --- watches -----------------------------------------------------------
    @staticmethod
    def _row_to_watch(row) -> Watch:
        cfg = json.loads(row["config"])
        return Watch(id=row["id"], name=row["name"], active=bool(row["active"]),
                     created_at=datetime.fromisoformat(row["created_at"]), **cfg)

    @staticmethod
    def _config(w: WatchIn) -> str:
        return w.model_dump_json(exclude={"name", "active"})

    def list_watches(self, user_id: int | None, active_only: bool = False) -> list[Watch]:
        sql, args = "SELECT * FROM watches WHERE user_id IS ?", [user_id]
        if active_only:
            sql += " AND active = 1"
        return [self._row_to_watch(r) for r in self.db.query(sql + " ORDER BY id", args)]

    def get_watch(self, watch_id: int, user_id: int) -> Watch | None:
        row = self.db.one("SELECT * FROM watches WHERE id = ? AND user_id = ?", (watch_id, user_id))
        return self._row_to_watch(row) if row else None

    def create_watch(self, user_id: int, w: WatchIn) -> Watch:
        cur = self.db.run(
            "INSERT INTO watches(name, active, config, created_at, user_id) VALUES (?, ?, ?, ?, ?)",
            (w.name, int(w.active), self._config(w), datetime.now().isoformat(timespec="seconds"), user_id),
        )
        return self.get_watch(cur.lastrowid, user_id)  # type: ignore[return-value]

    def update_watch(self, watch_id: int, user_id: int, w: WatchIn) -> Watch | None:
        cur = self.db.run("UPDATE watches SET name = ?, active = ?, config = ? WHERE id = ? AND user_id = ?",
                          (w.name, int(w.active), self._config(w), watch_id, user_id))
        return self.get_watch(watch_id, user_id) if cur.rowcount else None

    # --- web push ---------------------------------------------------------------
    def push_subscriptions(self, user_id: int) -> list[dict]:
        return [json.loads(r["data"]) for r in self.db.query(
            "SELECT data FROM push_subscriptions WHERE user_id = ? ORDER BY created_at", (user_id,))]

    def add_push_subscription(self, user_id: int, sub: dict) -> None:
        self.db.run("INSERT OR REPLACE INTO push_subscriptions(user_id, endpoint, data, created_at) VALUES (?, ?, ?, ?)",
                    (user_id, sub["endpoint"], json.dumps(sub), datetime.now().isoformat(timespec="seconds")))

    def remove_push_subscription(self, user_id: int, endpoint: str) -> None:
        self.db.run("DELETE FROM push_subscriptions WHERE user_id = ? AND endpoint = ?", (user_id, endpoint))

    def user_id_by_chat(self, chat_id: str) -> int | None:
        """Who linked this Telegram chat in their profile."""
        for r in self.db.query("SELECT user_id, data FROM profiles WHERE data LIKE ?", (f'%"{chat_id}"%',)):
            if str(json.loads(r["data"]).get("telegram_chat_id") or "") == str(chat_id):
                return r["user_id"]
        return None

    # --- target-price alerts --------------------------------------------------
    def last_alert(self, watch_id: int) -> tuple[float, datetime] | None:
        r = self.db.one("SELECT price, alerted_at FROM watch_alerts WHERE watch_id = ? AND alerted_at IS NOT NULL", (watch_id,))
        return (r["price"], datetime.fromisoformat(r["alerted_at"])) if r else None

    def set_alert(self, watch_id: int, price: float, at: datetime) -> None:
        self.db.run("INSERT INTO watch_alerts(watch_id, price, alerted_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(watch_id) DO UPDATE SET price = excluded.price, alerted_at = excluded.alerted_at",
                    (watch_id, price, at.isoformat()))

    def alert_checked_at(self, watch_id: int) -> datetime | None:
        r = self.db.one("SELECT checked_at FROM watch_alerts WHERE watch_id = ? AND checked_at IS NOT NULL", (watch_id,))
        return datetime.fromisoformat(r["checked_at"]) if r else None

    def mark_alert_checked(self, watch_id: int, at: datetime) -> None:
        self.db.run("INSERT INTO watch_alerts(watch_id, checked_at) VALUES (?, ?) "
                    "ON CONFLICT(watch_id) DO UPDATE SET checked_at = excluded.checked_at", (watch_id, at.isoformat()))

    def delete_watch(self, watch_id: int, user_id: int) -> bool:
        return self.db.run("DELETE FROM watches WHERE id = ? AND user_id = ?", (watch_id, user_id)).rowcount > 0

    def users_with_active_watches(self) -> list[int]:
        return [r["user_id"] for r in self.db.query(
            "SELECT DISTINCT w.user_id FROM watches w JOIN users u ON u.id = w.user_id WHERE w.active = 1 AND u.disabled = 0")]

    def adopt_orphans(self, user_id: int) -> None:
        """Hand data from the single-user era to the first admin."""
        for table in ("watches", "reports"):
            self.db.run(f"UPDATE {table} SET user_id = ? WHERE user_id IS NULL", (user_id,))
        legacy = self.db.one("SELECT value FROM settings WHERE key = 'profile'")
        if legacy and not self.db.one("SELECT 1 FROM profiles WHERE user_id = ?", (user_id,)):
            self.db.run("INSERT INTO profiles(user_id, data) VALUES (?, ?)", (user_id, legacy["value"]))

    # --- price history -----------------------------------------------------
    def save_observations(self, watch_id: int, run_at: datetime, offers: list[Offer]) -> None:
        rows = [
            (watch_id, run_at.isoformat(timespec="seconds"), o.origin, o.destination, o.depart_at.isoformat(),
             o.return_at.isoformat() if o.return_at else None, o.airline, o.stops, o.price, o.currency, o.link)
            for o in offers
        ]
        with self.db.lock, self.db.conn:
            self.db.conn.executemany(
                "INSERT INTO observations(watch_id, run_at, origin, destination, depart_at, return_at,"
                " airline, stops, price, currency, link) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                rows,
            )

    def _daily_min(self, watch_id: int, since: datetime, destination: str | None = None) -> dict[str, dict[str, float]]:
        sql = ("SELECT destination, substr(run_at, 1, 10) AS day, MIN(price) AS price FROM observations"
               " WHERE watch_id = ? AND run_at >= ?")
        args: list = [watch_id, since.isoformat(timespec="seconds")]
        if destination:
            sql += " AND destination = ?"
            args.append(destination)
        out: dict[str, dict[str, float]] = defaultdict(dict)
        for r in self.db.query(sql + " GROUP BY destination, day ORDER BY day", args):
            out[r["destination"]][r["day"]] = r["price"]
        return out

    def stats(self, watch_id: int, before: datetime, days: int = 60) -> dict[str, PriceStats]:
        """Per destination: last earlier day's price, lowest and median over the window."""
        series = self._daily_min(watch_id, before - timedelta(days=days))
        today = before.date().isoformat()
        result = {}
        for dest, by_day in series.items():
            prices = [p for d, p in sorted(by_day.items()) if d < today]
            if prices:
                result[dest] = PriceStats(previous=prices[-1], lowest=min(prices),
                                          median=statistics.median(prices), samples=len(prices))
        return result

    def history(self, watch_id: int, days: int = 90, destination: str | None = None) -> dict[str, list[dict]]:
        series = self._daily_min(watch_id, datetime.now() - timedelta(days=days), destination)
        return {dest: [{"day": d, "price": p} for d, p in sorted(by_day.items())] for dest, by_day in series.items()}

    # --- reports -----------------------------------------------------------
    def save_report(self, user_id: int, title: str, html: str, summary: dict, delivered: list[str]) -> int:
        cur = self.db.run(
            "INSERT INTO reports(created_at, title, html, summary, delivered, user_id) VALUES (?, ?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), title, html, json.dumps(summary), ",".join(delivered), user_id),
        )
        return cur.lastrowid  # type: ignore[return-value]

    def list_reports(self, user_id: int, limit: int = 60) -> list[dict]:
        rows = self.db.query("SELECT id, created_at, title, summary, delivered FROM reports WHERE user_id = ?"
                             " ORDER BY id DESC LIMIT ?", (user_id, limit))
        return [{"id": r["id"], "created_at": r["created_at"], "title": r["title"],
                 "summary": json.loads(r["summary"]), "delivered": [d for d in r["delivered"].split(",") if d]}
                for r in rows]

    def report_html(self, report_id: int, user_id: int) -> str | None:
        row = self.db.one("SELECT html FROM reports WHERE id = ? AND user_id = ?", (report_id, user_id))
        return row["html"] if row else None

    def last_report_on(self, user_id: int) -> date | None:
        row = self.db.one("SELECT last_report_on FROM user_state WHERE user_id = ?", (user_id,))
        return date.fromisoformat(row["last_report_on"]) if row and row["last_report_on"] else None

    def mark_reported(self, user_id: int, day: date) -> None:
        self.db.run("INSERT INTO user_state(user_id, last_report_on) VALUES (?, ?)"
                    " ON CONFLICT(user_id) DO UPDATE SET last_report_on = excluded.last_report_on", (user_id, day.isoformat()))

    # --- traveller profile ---------------------------------------------------
    def get_profile(self, user_id: int) -> Profile:
        row = self.db.one("SELECT data FROM profiles WHERE user_id = ?", (user_id,))
        return Profile.model_validate_json(row["data"]) if row else Profile()

    def has_profile(self, user_id: int) -> bool:
        return self.db.one("SELECT 1 FROM profiles WHERE user_id = ?", (user_id,)) is not None

    def save_profile(self, user_id: int, profile: Profile) -> Profile:
        self.db.run("INSERT INTO profiles(user_id, data) VALUES (?, ?)"
                    " ON CONFLICT(user_id) DO UPDATE SET data = excluded.data", (user_id, profile.model_dump_json()))
        return profile

    # --- saved door-to-door routes -------------------------------------------
    def save_plan(self, user_id: int, name: str, request: dict, ui: dict, result: dict, chosen: dict | None = None) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        cur = self.db.run("INSERT INTO saved_plans(user_id, name, request, ui, result, created_at, refreshed_at, chosen)"
                          " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                          (user_id, name, json.dumps(request, default=str), json.dumps(ui), json.dumps(result), now, now,
                           json.dumps(chosen) if chosen else None))
        return cur.lastrowid  # type: ignore[return-value]

    def set_plan_chosen(self, plan_id: int, user_id: int, chosen: dict | None) -> None:
        self.db.run("UPDATE saved_plans SET chosen = ? WHERE id = ? AND user_id = ?",
                    (json.dumps(chosen) if chosen else None, plan_id, user_id))

    def set_plan_outcome(self, plan_id: int, user_id: int, outcome: str) -> None:
        self.db.run("UPDATE saved_plans SET outcome = ? WHERE id = ? AND user_id = ?", (outcome, plan_id, user_id))

    def mark_plan_asked(self, plan_id: int) -> None:
        self.db.run("UPDATE saved_plans SET asked_at = ? WHERE id = ?", (datetime.now().isoformat(timespec="seconds"), plan_id))

    def plans_awaiting_answer(self, user_id: int | None = None) -> list[dict]:
        """Saved trips whose dates are over and nobody has said whether they went."""
        sql, args = "SELECT * FROM saved_plans WHERE outcome IS NULL", []
        if user_id is not None:
            sql += " AND user_id = ?"
            args.append(user_id)
        today = date.today().isoformat()
        out = []
        for r in self.db.query(sql, args):
            p = self._plan(r)
            end = p["request"].get("return_date") or p["request"]["depart"]
            if end < today:
                out.append(p)
        return out

    # --- trips taken and countries visited ------------------------------------
    def add_trip(self, user_id: int, plan_id: int | None, name: str, depart: str, return_date: str | None, data: dict) -> int:
        cur = self.db.run("INSERT INTO trips(user_id, plan_id, name, depart, return_date, data, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (user_id, plan_id, name, depart, return_date, json.dumps(data), datetime.now().isoformat(timespec="seconds")))
        return cur.lastrowid  # type: ignore[return-value]

    def list_trips(self, user_id: int) -> list[dict]:
        rows = self.db.query("SELECT * FROM trips WHERE user_id = ? ORDER BY depart DESC", (user_id,))
        return [{"id": r["id"], "plan_id": r["plan_id"], "name": r["name"], "depart": r["depart"], "return_date": r["return_date"],
                 **json.loads(r["data"])} for r in rows]

    def delete_trip(self, trip_id: int, user_id: int) -> bool:
        return self.db.run("DELETE FROM trips WHERE id = ? AND user_id = ?", (trip_id, user_id)).rowcount > 0

    def visited(self, user_id: int) -> set[str]:
        return {r["iso2"] for r in self.db.query("SELECT iso2 FROM visited WHERE user_id = ?", (user_id,))}

    def set_visited(self, user_id: int, iso2: str, on: bool) -> None:
        """Unmarking a country also drops the cities marked in it, or the country would stay on the map."""
        if on:
            self.db.run("INSERT OR IGNORE INTO visited(user_id, iso2) VALUES (?, ?)", (user_id, iso2))
        else:
            self.db.run("DELETE FROM visited WHERE user_id = ? AND iso2 = ?", (user_id, iso2))
            self.db.run("DELETE FROM visited_cities WHERE user_id = ? AND country_code = ?", (user_id, iso2))

    # --- profile photos ---------------------------------------------------------
    def avatar(self, user_id: int) -> tuple[str, bytes, str] | None:
        r = self.db.one("SELECT mime, data, updated_at FROM avatars WHERE user_id = ?", (user_id,))
        return (r["mime"], bytes(r["data"]), r["updated_at"]) if r else None

    def avatar_version(self, user_id: int) -> str | None:
        r = self.db.one("SELECT updated_at FROM avatars WHERE user_id = ?", (user_id,))
        return r["updated_at"] if r else None

    def set_avatar(self, user_id: int, mime: str, data: bytes) -> str:
        now = datetime.now().isoformat(timespec="microseconds")
        self.db.run("INSERT OR REPLACE INTO avatars(user_id, mime, data, updated_at) VALUES (?, ?, ?, ?)", (user_id, mime, data, now))
        return now

    def delete_avatar(self, user_id: int) -> None:
        self.db.run("DELETE FROM avatars WHERE user_id = ?", (user_id,))

    def visited_cities(self, user_id: int) -> list[dict]:
        rows = self.db.query("SELECT code, name, country_code, lat, lon FROM visited_cities WHERE user_id = ? ORDER BY name",
                             (user_id,))
        return [dict(r) for r in rows]

    def add_visited_city(self, user_id: int, code: str, name: str, country_code: str, lat: float | None, lon: float | None) -> None:
        self.db.run("INSERT OR REPLACE INTO visited_cities(user_id, code, name, country_code, lat, lon) VALUES (?, ?, ?, ?, ?, ?)",
                    (user_id, code, name, country_code, lat, lon))

    def remove_visited_city(self, user_id: int, code: str) -> bool:
        return self.db.run("DELETE FROM visited_cities WHERE user_id = ? AND code = ?", (user_id, code)).rowcount > 0

    def list_plans(self, user_id: int) -> list[dict]:
        rows = self.db.query("SELECT * FROM saved_plans WHERE user_id = ? ORDER BY refreshed_at DESC", (user_id,))
        return [self._plan(r) for r in rows]

    def get_plan_any(self, plan_id: int) -> dict | None:
        """Owner-agnostic lookup for trusted callers (the Telegram bot checks the chat itself)."""
        r = self.db.one("SELECT * FROM saved_plans WHERE id = ?", (plan_id,))
        return self._plan(r) if r else None

    def get_plan(self, plan_id: int, user_id: int) -> dict | None:
        r = self.db.one("SELECT * FROM saved_plans WHERE id = ? AND user_id = ?", (plan_id, user_id))
        return self._plan(r) if r else None

    def update_plan_result(self, plan_id: int, user_id: int, result: dict) -> None:
        self.db.run("UPDATE saved_plans SET result = ?, refreshed_at = ? WHERE id = ? AND user_id = ?",
                    (json.dumps(result), datetime.now().isoformat(timespec="seconds"), plan_id, user_id))

    def delete_plan(self, plan_id: int, user_id: int) -> bool:
        return self.db.run("DELETE FROM saved_plans WHERE id = ? AND user_id = ?", (plan_id, user_id)).rowcount > 0

    @staticmethod
    def _plan(r) -> dict:
        return {"id": r["id"], "user_id": r["user_id"], "name": r["name"], "request": json.loads(r["request"]), "ui": json.loads(r["ui"]),
                "result": json.loads(r["result"]), "created_at": r["created_at"], "refreshed_at": r["refreshed_at"],
                "chosen": json.loads(r["chosen"]) if r["chosen"] else None, "outcome": r["outcome"], "asked_at": r["asked_at"]}

    # --- saved stays -----------------------------------------------------------
    def save_stay(self, user_id: int, stay: dict) -> int:
        cur = self.db.run("INSERT INTO saved_stays(user_id, check_in, check_out, data, created_at) VALUES (?, ?, ?, ?, ?)",
                          (user_id, stay["check_in"], stay["check_out"], json.dumps(stay),
                           datetime.now().isoformat(timespec="seconds")))
        return cur.lastrowid  # type: ignore[return-value]

    def list_stays(self, user_id: int) -> list[dict]:
        rows = self.db.query("SELECT * FROM saved_stays WHERE user_id = ? ORDER BY check_in, id", (user_id,))
        return [{**json.loads(r["data"]), "id": r["id"], "created_at": r["created_at"]} for r in rows]

    def delete_stay(self, stay_id: int, user_id: int) -> bool:
        return self.db.run("DELETE FROM saved_stays WHERE id = ? AND user_id = ?", (stay_id, user_id)).rowcount > 0

    # --- per-user SerpApi usage --------------------------------------------
    def serpapi_used(self, user_id: int, day: date) -> int:
        row = self.db.one("SELECT serpapi FROM usage WHERE user_id = ? AND day = ?", (user_id, day.isoformat()))
        return row["serpapi"] if row else 0

    def count_serpapi(self, user_id: int, day: date) -> None:
        self.db.run("INSERT INTO usage(user_id, day, serpapi) VALUES (?, ?, 1)"
                    " ON CONFLICT(user_id, day) DO UPDATE SET serpapi = serpapi + 1", (user_id, day.isoformat()))

    # --- API response cache (saves paid API credits) -----------------------
    def cache_read(self, key: str) -> tuple[float, str] | None:
        row = self.db.one("SELECT created_at, body FROM api_cache WHERE key = ?", (key,))
        return (row["created_at"], row["body"]) if row else None

    def cache_stats(self) -> dict:
        r = self.db.one("SELECT COUNT(*) AS n, COALESCE(SUM(LENGTH(body)), 0) AS bytes FROM api_cache")
        return {"entries": r["n"], "bytes": r["bytes"]}

    def cache_put(self, key: str, body: str) -> None:
        with self.db.lock, self.db.conn:
            self.db.conn.execute("INSERT OR REPLACE INTO api_cache(key, created_at, body) VALUES (?, ?, ?)", (key, time.time(), body))
            self.db.conn.execute("DELETE FROM api_cache WHERE created_at < ?", (time.time() - 7 * 86400,))
