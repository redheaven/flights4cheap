"""Daily copies of the database: users, watches, trips and price history live in one SQLite file.

SQLite's online backup copies a consistent snapshot while the app keeps writing. Copies are gzipped and
kept for a number of days in a folder that should sit outside the data volume (a host folder mounted at
/backups), so losing the volume doesn't take the copies with it."""
from __future__ import annotations

import asyncio
import gzip
import logging
import os
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

log = logging.getLogger(__name__)

PREFIX = "f4c-"
SUFFIX = ".db.gz"


def backup_name(day: date) -> str:
    return f"{PREFIX}{day.isoformat()}{SUFFIX}"


def make_backup(db_path: Path, dest_dir: Path, day: date) -> Path:
    """A consistent copy of the live database, gzipped; written under a temporary name and renamed when complete."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    final = dest_dir / backup_name(day)
    raw = dest_dir / f".{final.name}.tmp.db"
    try:
        src, dst = sqlite3.connect(db_path), sqlite3.connect(raw)
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
        tmp = dest_dir / f".{final.name}.tmp"
        with open(raw, "rb") as f_in, gzip.open(tmp, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)
        os.chmod(tmp, 0o600)  # password hashes and TOTP secrets are in there
        tmp.replace(final)
    finally:
        raw.unlink(missing_ok=True)
    return final


def backups(dest_dir: Path) -> list[Path]:
    """Finished copies, newest first."""
    if not dest_dir.exists():
        return []
    return sorted((p for p in dest_dir.glob(f"{PREFIX}*{SUFFIX}") if not p.name.startswith(".")), reverse=True)


def prune(dest_dir: Path, keep: int) -> list[Path]:
    """Delete all but the newest `keep` copies; returns what was removed."""
    old = backups(dest_dir)[keep:]
    for p in old:
        p.unlink(missing_ok=True)
    return old


def pick_dir(preferred: Path, fallback: Path) -> Path:
    """The mounted backup folder if the app can write there, else a folder in the data volume."""
    try:
        preferred.mkdir(parents=True, exist_ok=True)
        probe = preferred / ".write-test"
        probe.write_bytes(b"")
        probe.unlink()
        return preferred
    except OSError:
        log.warning("cannot write backups to %s; using %s. Mount a writable host folder there "
                    "(owned by uid 10001) to keep copies outside the data volume.", preferred, fallback)
        return fallback


class Backups:
    def __init__(self, db_path: Path, dest_dir: Path, keep: int = 14, today=date.today):
        self.db_path, self.dest_dir, self.keep, self._today = db_path, dest_dir, keep, today

    def status(self) -> dict:
        found = backups(self.dest_dir)
        last = found[0] if found else None
        return {"dir": str(self.dest_dir), "count": len(found), "keep": self.keep,
                "last": last.name if last else None,
                "last_at": datetime.fromtimestamp(last.stat().st_mtime).isoformat(timespec="minutes") if last else None,
                "last_bytes": last.stat().st_size if last else 0}

    async def run(self) -> Path:
        path = await asyncio.to_thread(make_backup, self.db_path, self.dest_dir, self._today())
        removed = await asyncio.to_thread(prune, self.dest_dir, self.keep)
        log.info("database backup %s (%d KB), %d old removed", path.name, path.stat().st_size // 1024, len(removed))
        return path

    async def loop(self) -> None:
        """Today's copy once a day, checked hourly; a restart doesn't make a second one."""
        while True:
            try:
                if not (self.dest_dir / backup_name(self._today())).exists():
                    await self.run()
            except Exception:
                log.exception("database backup failed")
            await asyncio.sleep(3600)
