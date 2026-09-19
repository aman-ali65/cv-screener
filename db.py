"""SQLite storage. A fresh connection per call keeps this safe across Flask threads and the worker thread."""
import json
import os
import sqlite3
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
CV_DIR = os.path.join(DATA_DIR, "cvs")
DB_PATH = os.path.join(DATA_DIR, "screener.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS candidates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  filename TEXT NOT NULL,
  stored_name TEXT NOT NULL,
  file_hash TEXT UNIQUE,
  name TEXT,
  email TEXT,
  phone TEXT,
  github_username TEXT,
  github_manual INTEGER DEFAULT 0,
  linkedin_url TEXT,
  links_json TEXT DEFAULT '[]',
  cv_repo_links_json TEXT DEFAULT '[]',
  cv_text TEXT,
  github_json TEXT,
  github_fetched_at TEXT,
  heuristics_json TEXT,
  analysis_json TEXT,
  passion_score INTEGER,
  match_score INTEGER,
  match_verdict TEXT,
  summary TEXT,
  status TEXT DEFAULT 'new',
  notes TEXT DEFAULT '',
  linkedin_checked INTEGER DEFAULT 0,
  proc_state TEXT DEFAULT 'queued',
  proc_error TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT
);
CREATE INDEX IF NOT EXISTS idx_candidates_proc_state ON candidates(proc_state);
CREATE INDEX IF NOT EXISTS idx_candidates_status ON candidates(status);
CREATE INDEX IF NOT EXISTS idx_candidates_scores ON candidates(passion_score, match_score);
"""

COLUMNS = {
    "filename", "stored_name", "file_hash", "name", "email", "phone",
    "github_username", "github_manual", "linkedin_url", "links_json",
    "cv_repo_links_json", "cv_text", "github_json", "github_fetched_at",
    "heuristics_json", "analysis_json", "passion_score", "match_score",
    "match_verdict", "summary", "status", "notes", "linkedin_checked",
    "proc_state", "proc_error",
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init():
    os.makedirs(CV_DIR, exist_ok=True)
    with connect() as c:
        c.executescript(SCHEMA)


def add_candidate(filename, stored_name, file_hash):
    """Returns the new id, or None if this exact file was already uploaded."""
    with connect() as c:
        try:
            cur = c.execute(
                "INSERT INTO candidates (filename, stored_name, file_hash, created_at, updated_at) VALUES (?,?,?,?,?)",
                (filename, stored_name, file_hash, now(), now()),
            )
            return cur.lastrowid
        except sqlite3.IntegrityError:
            return None


def get(cid):
    with connect() as c:
        row = c.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    return dict(row) if row else None


def exists(cid):
    """Fast check whether a candidate exists without fetching row data."""
    if cid is None:
        return False
    with connect() as c:
        row = c.execute("SELECT 1 FROM candidates WHERE id=?", (cid,)).fetchone()
    return row is not None


def all_candidates():
    with connect() as c:
        rows = c.execute("SELECT * FROM candidates ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def update(cid, **fields):
    bad = set(fields) - COLUMNS
    if bad:
        raise ValueError(f"Unknown columns: {bad}")
    if not fields:
        return
    fields["updated_at"] = now()
    sets = ", ".join(f"{k}=?" for k in fields)
    with connect() as c:
        c.execute(f"UPDATE candidates SET {sets} WHERE id=?", (*fields.values(), cid))


def delete(cid):
    with connect() as c:
        c.execute("DELETE FROM candidates WHERE id=?", (cid,))


def ids_in_states(states):
    marks = ",".join("?" for _ in states)
    with connect() as c:
        rows = c.execute(f"SELECT id FROM candidates WHERE proc_state IN ({marks}) ORDER BY id", tuple(states)).fetchall()
    return [r["id"] for r in rows]


def get_setting(key, default=""):
    with connect() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key, value):
    with connect() as c:
        c.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )


def loads(text, default=None):
    if not text:
        return default
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return default
