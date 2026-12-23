"""The database must survive upgrades, failed upgrades, damage and a second process."""
import subprocess
import sqlite3
import sys
from pathlib import Path

import pytest

import db
import logic
import manage
import push


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path)
    return tmp_path


def old_database(path):
    """What the first release left behind: schema 1 without a version number."""
    con = sqlite3.connect(path / "dashboard.db")
    con.executescript(db.MIGRATIONS[0])
    con.execute("INSERT INTO users(username,password,token,theme) VALUES('ann','x','t','night'),('bo','x','u','rose')")
    con.execute("INSERT INTO items(kind,title) VALUES('todo','keep me')")
    con.commit()
    con.close()


def value(sql):
    con = db.connect()
    try:
        return con.execute(sql).fetchone()[0]
    finally:
        con.close()


def test_upgrade_keeps_data_and_backs_up(data):
    old_database(data)
    db.init()
    db.init()  # harmless to repeat
    assert value("SELECT title FROM items") == "keep me"
    assert value("SELECT group_concat(theme) FROM users") == "dark,light"
    assert value("PRAGMA user_version") == len(db.MIGRATIONS)
    assert len(list((data / "backups").glob("before-v*/dashboard.db"))) == 1


def test_failed_upgrade_changes_nothing(data, monkeypatch):
    db.init()
    good = len(db.MIGRATIONS)
    monkeypatch.setattr(db, "MIGRATIONS", db.MIGRATIONS + ["CREATE TABLE extra(a); INSERT INTO missing VALUES(1)"])
    with pytest.raises(sqlite3.OperationalError):
        db.init()
    assert value("PRAGMA user_version") == good
    assert value("SELECT count(*) FROM sqlite_master WHERE name='extra'") == 0


def test_newer_database_refused(data):
    db.init()
    con = db.connect()
    con.execute("PRAGMA user_version=999")
    con.close()
    with pytest.raises(RuntimeError, match="newer"):
        db.init()


@pytest.mark.parametrize("ruin", [
    lambda raw: raw[:4096] + b"\xff" * (len(raw) - 4096), lambda raw: b"junk" * 9000, lambda raw: bytes(100) + raw[100:],
    lambda raw: raw[:len(raw) // 2], lambda raw: b"",
], ids=["pages", "junk", "header", "cut short", "empty"])
def test_daily_backup_then_restore_after_damage(data, ruin):
    old_database(data)
    db.init()
    push.key_path()
    manage.chores()
    today = data / "backups" / logic.today().isoformat()
    assert (today / "vapid.pem").exists()
    raw = ruin((data / "dashboard.db").read_bytes())
    (data / "dashboard.db").write_bytes(raw)
    (data / "dashboard.db-journal").write_bytes(b"left over")
    if raw:  # an empty file counts as a new database
        with pytest.raises((RuntimeError, sqlite3.DatabaseError)):
            db.init()
    manage.main(["restore", today.name])
    db.init()
    assert value("SELECT title FROM items") == "keep me"
    if raw:
        assert (data / "backups/before-restore/dashboard.db").read_bytes() == raw
    assert not (data / "dashboard.db-journal").exists()


def add(title):
    con = db.connect()
    with con:
        con.execute("INSERT INTO items(kind,title) VALUES('todo',?)", (title,))
    con.close()


def make_backup(name):
    con = db.connect()
    db.backup(con, name)
    con.close()


def test_undoing_a_restore_loses_nothing(data):
    db.init()
    (data / "secret").write_text("old key")
    make_backup("old")
    (data / "secret").write_text("new key")
    add("first")
    assert db.restore("old") == "before-restore"
    assert (data / "secret").read_text() == "old key"
    assert (data / "backups/before-restore/secret").read_text() == "new key"
    add("second")
    assert db.restore("before-restore") == "before-restore-2"
    assert value("SELECT title FROM items") == "first"
    db.restore("before-restore-2")
    assert value("SELECT title FROM items") == "second"


def crash_mid_write(data):
    """Leave the live database half-written, needing its journal."""
    con = db.connect()
    con.execute("PRAGMA cache_size=1")  # spill to disk before the commit that never comes
    con.execute("UPDATE items SET title='half-written'")
    con.executemany("INSERT INTO pings(text) VALUES(?)", [("x" * 500,)] * 500)  # pushes the items page out too
    crashed = {f: (data / f).read_bytes() for f in ("dashboard.db", "dashboard.db-journal")}
    con.close()
    for name, content in crashed.items():
        (data / name).write_bytes(content)


@pytest.mark.parametrize("crashed", [False, True])
def test_restore_interrupted_at_every_step(tmp_path, monkeypatch, crashed):
    """Break each file operation in turn, retry, and undo with the name the retry gives."""
    real = {"copy2": db.shutil.copy2, "replace": Path.replace, "unlink": Path.unlink}
    left = [0]

    def breaks(name):
        def step(source, *args, **kw):
            left[0] -= 1
            if left[0] == 0:
                if name == "copy2":
                    Path(args[0]).write_bytes(b"")  # a full disk leaves an empty file behind
                raise OSError("interrupted")
            return real[name](source, *args, **kw)
        return step

    for stop in range(1, 50):
        data = tmp_path / str(stop)
        monkeypatch.setattr(db, "DATA", data)
        db.init()
        (data / "secret").write_text("new")
        (data / "vapid.pem").write_text("new")
        make_backup("old")
        add("precious")
        if crashed:
            crash_mid_write(data)
        left[0] = stop
        with monkeypatch.context() as m:
            m.setattr(db.shutil, "copy2", breaks("copy2"))
            m.setattr(Path, "replace", breaks("replace"))
            m.setattr(Path, "unlink", breaks("unlink"))
            try:
                db.restore("old")
                break  # got through without reaching the broken step: every step has been tried
            except OSError:
                pass
        assert value("SELECT title FROM items") == "precious", stop
        name = db.restore("old")
        assert value("SELECT count(*) FROM items") == 0
        for folder in (data / "backups").glob("before-restore*/dashboard.db"):
            con = sqlite3.connect(folder)
            assert con.execute("SELECT title FROM items").fetchall() == [("precious",)], (stop, folder)
            con.close()
        db.restore(name)
        assert value("SELECT title FROM items") == "precious", stop
    assert 8 < stop < 49


def test_missing_database_with_a_stray_journal(data):
    db.init()
    make_backup("old")
    (data / "dashboard.db").unlink()
    (data / "dashboard.db-journal").write_bytes(b"left over")
    db.restore("old")
    assert (data / "backups/before-restore/dashboard.db-journal").read_bytes() == b"left over"
    assert not (data / "dashboard.db-journal").exists()


def test_damaged_backup_is_refused(data):
    db.init()
    add("live")
    (data / "backups/bad").mkdir(parents=True)
    (data / "backups/bad/dashboard.db").write_bytes(b"junk" * 2000)
    with pytest.raises(sqlite3.DatabaseError):
        db.restore("bad")
    assert value("SELECT title FROM items") == "live"
    assert [p.name for p in (data / "backups").iterdir()] == ["bad"]


def test_only_old_daily_backups_are_pruned(data):
    db.init()
    con = db.connect()
    for d in range(1, 20):
        db.backup(con, f"2026-01-{d:02}")
    db.backup(con, "before-v9")
    con.close()
    names = sorted(p.name for p in (data / "backups").iterdir())
    assert names[0] == "2026-01-06" and names[-1] == "before-v9" and len(names) == db.KEEP + 1


def test_one_process_at_a_time(data):
    held = db.lock()
    r = subprocess.run([sys.executable, "manage.py", "backup"], cwd=Path(db.__file__).parent, capture_output=True, text=True,
                       env={"DATA_DIR": str(data), "PATH": ""})
    held.close()
    assert r.returncode and "Stop it first" in r.stderr


def test_two_user_limit(clients):
    con = db.connect()
    with pytest.raises(SystemExit):
        manage.add_user(con, "cat", "x")
    con.close()
