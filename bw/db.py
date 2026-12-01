"""SQLite storage. One small file, one person.

Everything the user enters goes through the API's checked forms before it lands here.
The AI never writes to this database.

Tables
  settings   key/value (name, created, ai notes)
  goals      the savings goals (one is active at a time)
  fund       money moved into (+) or out of (-) a goal fund
  spending   purchases, typed by hand or imported from a CSV
  income     money that came in (paychecks, gigs, gifts)
  imports    one row per uploaded CSV file
  daily      one row per day: the daily question and the daily advice
  chat       the coach conversation
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS goals (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, target REAL NOT NULL, deadline TEXT,
  why TEXT, created TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active', finished TEXT);
CREATE TABLE IF NOT EXISTS fund (
  id TEXT PRIMARY KEY, goal_id TEXT NOT NULL, amount REAL NOT NULL, date TEXT NOT NULL,
  note TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS spending (
  id TEXT PRIMARY KEY, date TEXT NOT NULL, amount REAL NOT NULL, category TEXT NOT NULL,
  note TEXT, merchant TEXT, payment TEXT NOT NULL DEFAULT 'account', source TEXT NOT NULL DEFAULT 'manual',
  import_id TEXT, dedupe TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS income (
  id TEXT PRIMARY KEY, date TEXT NOT NULL, amount REAL NOT NULL, note TEXT,
  source TEXT NOT NULL DEFAULT 'manual', import_id TEXT, dedupe TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS imports (
  id TEXT PRIMARY KEY, filename TEXT, kind TEXT NOT NULL, rows INTEGER, added INTEGER,
  skipped INTEGER, first_date TEXT, last_date TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS daily (
  date TEXT PRIMARY KEY, asked INTEGER NOT NULL DEFAULT 0, answer TEXT,
  advice TEXT, advice_source TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chat (
  id TEXT PRIMARY KEY, role TEXT NOT NULL, text TEXT NOT NULL, meta TEXT, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS spending_date ON spending(date);
CREATE INDEX IF NOT EXISTS income_date ON income(date);
"""


def db_path() -> Path:
    return Path(os.getenv("BUDGETWISE_DB") or (ROOT / "data" / "budgetwise.db"))


def today() -> date:
    """The app's 'today'. BUDGETWISE_TODAY lets tests and demos pin a date."""
    pinned = os.getenv("BUDGETWISE_TODAY")
    return date.fromisoformat(pinned) if pinned else date.today()


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


# Columns added after the first release. A database made by an older version gets them the
# first time it is opened, so nobody has to start over.
ADDED_COLUMNS = {"imports": [("file_hash", "TEXT"), ("info", "TEXT")]}
_ready: set[str] = set()


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = not path.exists()
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    if fresh or str(path) not in _ready:
        con.executescript(SCHEMA)
        for table, cols in ADDED_COLUMNS.items():
            have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
            for name, kind in cols:
                if name not in have:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        con.commit()
        _ready.add(str(path))
    return con


def q(sql: str, args=()) -> list[dict]:
    with connect() as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def one(sql: str, args=()) -> dict | None:
    rows = q(sql, args)
    return rows[0] if rows else None


def x(sql: str, args=()) -> None:
    with connect() as con:
        con.execute(sql, args)


def xmany(sql: str, rows) -> None:
    with connect() as con:
        con.executemany(sql, rows)


def get_setting(key: str, default=None):
    row = one("SELECT value FROM settings WHERE key=?", (key,))
    return json.loads(row["value"]) if row else default


def set_setting(key: str, value) -> None:
    x(
        "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )


def reset() -> None:
    with connect() as con:
        for t in (
            "settings",
            "goals",
            "fund",
            "spending",
            "income",
            "imports",
            "daily",
            "chat",
        ):
            con.execute(f"DELETE FROM {t}")
