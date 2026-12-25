"""SQLite: connection, versioned migrations, backup and restore. Data lives in DATA_DIR (default ./data).

One process owns the database (see lock()). WSL1's file locking loses writes when two processes share a
SQLite file, silently so in WAL mode, which is why the default rollback journal is kept.
"""
import fcntl
import os
import shutil
import sqlite3
from pathlib import Path

DATA = Path(os.environ.get("DATA_DIR") or Path(__file__).parent / "data")

# Never edit a released entry: append a new one. Statements are split on ";".
MIGRATIONS = ["""
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
  token TEXT UNIQUE NOT NULL, theme TEXT NOT NULL DEFAULT 'rose', layout TEXT NOT NULL DEFAULT '{}');
-- shared lists: kind is date, movie, grocery, todo or meal (meal notes = ingredients, one per line)
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,
  notes TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS marks(item_id INTEGER REFERENCES items ON DELETE CASCADE, user_id INTEGER,
  want INTEGER NOT NULL DEFAULT 0, rating INTEGER, PRIMARY KEY(item_id, user_id));
CREATE TABLE IF NOT EXISTS votes(item_id INTEGER REFERENCES items ON DELETE CASCADE, user_id INTEGER,
  day TEXT, yes INTEGER, PRIMARY KEY(item_id, user_id, day));
-- kind 'gift': only owner ever sees it. kind 'wish': both see it, owner never sees 'bought'.
CREATE TABLE IF NOT EXISTS gifts(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, owner INTEGER NOT NULL,
  title TEXT NOT NULL, price REAL, url TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
  bought INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, title TEXT NOT NULL,
  date TEXT NOT NULL, time TEXT NOT NULL DEFAULT '', repeat TEXT NOT NULL DEFAULT 'none',
  private INTEGER NOT NULL DEFAULT 0, countdown INTEGER NOT NULL DEFAULT 0, remind INTEGER,
  next_remind TEXT, done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL,
  lower_wins INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS results(game_id INTEGER REFERENCES games ON DELETE CASCADE, user_id INTEGER,
  day TEXT, score REAL, raw TEXT NOT NULL DEFAULT '', PRIMARY KEY(game_id, user_id, day));
CREATE TABLE IF NOT EXISTS answers(day TEXT, user_id INTEGER, text TEXT, PRIMARY KEY(day, user_id));
CREATE TABLE IF NOT EXISTS pings(id INTEGER PRIMARY KEY, user_id INTEGER, text TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS info(id INTEGER PRIMARY KEY, category TEXT NOT NULL, label TEXT NOT NULL, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS subs(endpoint TEXT PRIMARY KEY, user_id INTEGER NOT NULL, json TEXT NOT NULL);
""", """
UPDATE users SET theme = CASE theme WHEN 'night' THEN 'dark' ELSE 'light' END
""", """
-- main daily time for "games you haven't played" (NULL = off), and how far those reminders have been handled
ALTER TABLE users ADD COLUMN remind_at TEXT;
ALTER TABLE users ADD COLUMN reminded TEXT NOT NULL DEFAULT '';
-- one person's choices for one game: remind_at NULL = main time, '' = never. No row = the defaults.
CREATE TABLE game_prefs(user_id INTEGER, game_id INTEGER REFERENCES games ON DELETE CASCADE, remind_at TEXT,
  partner INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(user_id, game_id))
"""]

GAMES = [("Krillion", "https://krillion.io", 0), ("MapTap", "https://maptap.gg", 0),
         ("Wordle", "https://www.nytimes.com/games/wordle/index.html", 1), ("Daily Tens", "https://dailytens.com", 0)]


KEEP = 14


def connect():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    con = sqlite3.connect(DATA / "dashboard.db", timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA synchronous=FULL")
    return con


def lock():
    """Claim the database for this process, or return None. Hold on to the result to keep the claim."""
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = open(DATA / ".lock", "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def check(con):
    result = con.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        raise RuntimeError(f"Database damaged ({result}). Run: python manage.py restore")


def init():
    con = connect()
    con.isolation_level = None  # explicit transactions, so a failed migration rolls back completely
    try:
        check(con)
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError("This database was made by a newer version of the app.")
        if version < len(MIGRATIONS) and con.execute("SELECT 1 FROM sqlite_master").fetchone():
            backup(con, f"before-v{len(MIGRATIONS)}")
        for number, script in enumerate(MIGRATIONS[version:], version + 1):
            con.execute("BEGIN IMMEDIATE")
            try:
                for statement in script.split(";"):
                    con.execute(statement)
                if number == 1 and not con.execute("SELECT 1 FROM games").fetchone():
                    con.executemany("INSERT INTO games(name,url,lower_wins) VALUES(?,?,?)", GAMES)
                con.execute(f"PRAGMA user_version={number}")
                con.execute("COMMIT")
            except BaseException:
                con.execute("ROLLBACK")
                raise
    finally:
        con.close()


def backup(con, name):
    """Verified copy in backups/<name>. Old dated copies are pruned only after the new one checks out."""
    dest = DATA / "backups" / name
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    part = dest / "part.db"
    part.unlink(missing_ok=True)
    out = sqlite3.connect(part)
    try:
        con.backup(out)
        check(out)
    finally:
        out.close()
    part.replace(dest / "dashboard.db")
    for extra in ("vapid.pem", "secret"):
        if (DATA / extra).exists():
            shutil.copy2(DATA / extra, dest / extra)
    for old in sorted(dest.parent.glob("????-??-??"))[:-KEEP]:
        shutil.rmtree(old)


def restore(name):
    """Swap in a backup. What was there goes to a new before-restore folder, whose name is returned.

    Safe to interrupt anywhere: the live database is replaced last, after everything else is copied.
    """
    source = DATA / "backups" / name
    # rw, not ro: a copy taken mid-write needs its journal rolled back. Never creates a missing file.
    con = sqlite3.connect(f"file:{source / 'dashboard.db'}?mode=rw", uri=True)
    try:
        check(con)
    finally:
        con.close()
    if (DATA / "dashboard.db").exists():
        con = sqlite3.connect(DATA / "dashboard.db")  # connect() would already fail on a damaged file
        try:
            check(con)  # finishes any crashed write first, so the live file no longer needs its journal
        except (sqlite3.DatabaseError, RuntimeError):
            pass  # damaged: save it as it is
        finally:
            con.close()

    # Never reuse or delete a saved folder: it may hold the only good copy.
    saved, n = source.with_name("before-restore"), 1
    while saved.exists():
        n += 1
        saved = source.with_name(f"before-restore-{n}")
    saved.mkdir(mode=0o700)
    for f in ("dashboard.db-journal", "vapid.pem", "secret"):
        if (DATA / f).exists():
            shutil.copy2(DATA / f, saved / f)
    if (DATA / "dashboard.db").exists():  # last and by rename: a folder without it isn't offered as a backup
        shutil.copy2(DATA / "dashboard.db", saved / "part.db")
        (saved / "part.db").replace(saved / "dashboard.db")

    files = [f for f in ("vapid.pem", "secret", "dashboard.db") if (source / f).exists()]
    for f in files:
        shutil.copy2(source / f, DATA / f"{f}.part")
    os.sync()  # both copies safely on disk before anything live changes
    (DATA / "dashboard.db-journal").unlink(missing_ok=True)  # only left if the live file is damaged
    for f in files:
        (DATA / f"{f}.part").replace(DATA / f)
    return saved.name
