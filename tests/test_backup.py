import asyncio
import gzip
import sqlite3
import stat
from datetime import date

from app.backup import Backups, backups, make_backup, pick_dir, prune


def _db(path):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE watches (id INTEGER PRIMARY KEY, name TEXT)")
    con.execute("INSERT INTO watches(name) VALUES ('Cancun')")
    con.commit()
    return con


def test_backup_is_a_readable_private_gzip_of_the_live_db(tmp_path):
    live = _db(tmp_path / "f4c.db")  # still open, as in the running app
    out = make_backup(tmp_path / "f4c.db", tmp_path / "bk", date(2027, 1, 10))
    assert out.name == "f4c-2027-01-10.db.gz" and stat.S_IMODE(out.stat().st_mode) == 0o600
    restored = tmp_path / "restored.db"
    restored.write_bytes(gzip.decompress(out.read_bytes()))
    assert sqlite3.connect(restored).execute("SELECT name FROM watches").fetchall() == [("Cancun",)]
    assert not [p for p in (tmp_path / "bk").iterdir() if p.name.startswith(".")]  # no temp files left
    live.close()


def test_only_the_newest_copies_are_kept(tmp_path):
    d = tmp_path / "bk"
    d.mkdir()
    for day in range(1, 6):
        (d / f"f4c-2027-01-0{day}.db.gz").write_bytes(b"x")
    assert [p.name for p in prune(d, 3)] == ["f4c-2027-01-02.db.gz", "f4c-2027-01-01.db.gz"]
    assert [p.name for p in backups(d)] == ["f4c-2027-01-05.db.gz", "f4c-2027-01-04.db.gz", "f4c-2027-01-03.db.gz"]


def test_unwritable_backup_folder_falls_back_to_the_data_volume(tmp_path):
    blocked = tmp_path / "ro"
    blocked.write_text("a file where the folder should be")  # unwritable even for root, unlike chmod
    assert pick_dir(blocked, tmp_path / "data" / "backups") == tmp_path / "data" / "backups"
    assert pick_dir(tmp_path / "ok", tmp_path / "x") == tmp_path / "ok"


def test_status_after_a_run(tmp_path):
    _db(tmp_path / "f4c.db").close()
    b = Backups(tmp_path / "f4c.db", tmp_path / "bk", keep=14, today=lambda: date(2027, 1, 10))
    asyncio.run(b.run())
    st = b.status()
    assert st["count"] == 1 and st["last"] == "f4c-2027-01-10.db.gz" and st["last_bytes"] > 0
