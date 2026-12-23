"""SQLite schema and connection. Data lives in DATA_DIR (default ./data)."""
import os
import sqlite3
from pathlib import Path

DATA = Path(os.environ.get("DATA_DIR") or Path(__file__).parent / "data")

SCHEMA = """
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
"""

GAMES = [("Krillion", "https://krillion.io", 0), ("MapTap", "https://maptap.gg", 0),
         ("Wordle", "https://www.nytimes.com/games/wordle/index.html", 1), ("Daily Tens", "https://dailytens.com", 0)]


def connect():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    con = sqlite3.connect(DATA / "dashboard.db", timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init():
    con = connect()
    with con:
        con.executescript(SCHEMA)
        if not con.execute("SELECT 1 FROM games").fetchone():
            con.executemany("INSERT INTO games(name,url,lower_wins) VALUES(?,?,?)", GAMES)
    con.close()
