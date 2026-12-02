"""Entry requirements for every passport/destination pair, from the open Passport Index dataset (MIT)."""
from __future__ import annotations

import csv
import io
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

# Maintained continuation first, then the archived original as a fallback.
SOURCES = [
    "https://raw.githubusercontent.com/imorte/passport-index-data/main/passport-index-tidy-iso2.csv",
    "https://raw.githubusercontent.com/ilyankou/passport-index-dataset/master/passport-index-tidy-iso2.csv",
]
REFRESH_SECONDS = 7 * 24 * 3600
KINDS = ("home", "free", "arrival", "eta", "evisa", "required", "banned")


@dataclass(frozen=True)
class Entry:
    kind: str  # one of KINDS
    days: int | None = None


def parse_requirement(value: str) -> Entry | None:
    v = (value or "").strip().lower()
    if v == "-1":
        return Entry("home")
    if v.isdigit():
        return Entry("free", int(v))
    return {
        "visa free": Entry("free"),
        "visa on arrival": Entry("arrival"),
        "eta": Entry("eta"),
        "e-visa": Entry("evisa"),
        "visa required": Entry("required"),
        "no admission": Entry("banned"),
    }.get(v)


class VisaTable:
    def __init__(self, rows: dict[tuple[str, str], Entry], updated: str = ""):
        self._rows = rows
        self.updated = updated

    @classmethod
    def from_csv(cls, text: str, updated: str = "") -> "VisaTable":
        rows = {}
        for r in csv.DictReader(io.StringIO(text)):
            e = parse_requirement(r.get("Requirement", ""))
            if e and r.get("Passport") and r.get("Destination"):
                rows[(r["Passport"].upper(), r["Destination"].upper())] = e
        return cls(rows, updated)

    def entry(self, passport: str, destination: str) -> Entry | None:
        return self._rows.get(((passport or "").upper(), (destination or "").upper()))

    def destinations(self, passport: str) -> dict[str, Entry]:
        p = (passport or "").upper()
        return {d: e for (pp, d), e in self._rows.items() if pp == p}

    def __len__(self) -> int:
        return len(self._rows)


def load_visa_table(data_dir: Path, client: httpx.Client | None = None) -> VisaTable:
    """Cached copy when fresh; otherwise download; a stale cache beats nothing; empty table as last resort."""
    path = data_dir / "directory" / "passport-index.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.exists() and time.time() - path.stat().st_mtime < REFRESH_SECONDS
    if not fresh:
        own = client is None
        client = client or httpx.Client(timeout=30, follow_redirects=True)
        try:
            for url in SOURCES:
                try:
                    resp = client.get(url)
                    resp.raise_for_status()
                    if "Passport,Destination,Requirement" in resp.text[:100]:
                        path.write_text(resp.text)
                        break
                except httpx.HTTPError as exc:
                    log.warning("passport index download failed from %s: %s", url, exc.__class__.__name__)
        finally:
            if own:
                client.close()
    if not path.exists():
        return VisaTable({})
    updated = time.strftime("%Y-%m-%d", time.localtime(path.stat().st_mtime))
    try:
        return VisaTable.from_csv(path.read_text(), updated)
    except (OSError, csv.Error) as exc:
        log.warning("unreadable passport index cache: %s", exc)
        return VisaTable({})
