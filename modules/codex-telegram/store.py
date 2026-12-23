"""Durable state and project policy shared by the transport and sandbox supervisor."""

import json
import os
import re
import sqlite3
from pathlib import Path

ROOT = Path("/var/lib/homelab-agent")
QUEUE = Path("/var/lib/homelab-telegram/queue.sqlite")
NAME = re.compile(r"[a-z][a-z0-9_-]{0,39}")
SENSITIVE = re.compile(
    r"-----BEGIN [^-\n]*PRIVATE KEY|(?:sk-|gh[pousr]_|github_pat_|tskey-|xox[baprs]-)[\w-]{8,}|"
    r"\b\d{6,}:[\w-]{25,}|://[^\s/]+:[^\s/]+@|\b(?:AKIA|ASIA)[A-Z0-9]{16}|"
    r"\beyJ[\w-]{8,}\.eyJ[\w-]+\.|\bBearer\s+[\w.+/-]{8,}|"
    r"(?:password|passwd|secret|token|authorization|api[_-]?key)\s*[:=]\s*[^\s]{3,}|"
    r"(?m:^[A-Z_]{3,}=\S+\n[A-Z_]{3,}=)|[\x00\x1b\u202a-\u202e\u2066-\u2069]",
    re.IGNORECASE,
)
EXCLUDE = re.compile(
    r"(?i)^(?:\.git|\.codex|\.ssh|\.aws|\.gnupg|\.config|\.env.*|\.netrc|\.npmrc|"
    r"\.sops.*|secrets?|credentials?.*|auth\.json|id_.*|.*\.(?:enc\..*|key|pem|p12|pfx|pub|sqlite|db)|"
    r"\.agents|\.github|fish_variables|__pycache__|\.venv|node_modules|result)$"
)


def registry():
    data = json.loads(Path(os.environ["WORKSPACE_REGISTRY"]).read_text())
    result = {}
    for name, project in data.items():
        level = project.get("privacy", "disabled")
        if level == "disabled":
            continue
        if not NAME.fullmatch(name) or level not in ("full", "restricted", "status-only"):
            raise ValueError("Invalid project policy")
        result[name] = project
    return result


def users():
    path = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "users"
    ids = json.loads(path.read_text())
    if not isinstance(ids, list) or not ids or not all(type(i) is int and i > 0 for i in ids):
        raise ValueError("Invalid operator allowlist")
    return set(ids)


def database(path=QUEUE):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    # Retain the old polling watermark. Never reinterpret legacy approvals or jobs.
    db.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS cursor (id INTEGER PRIMARY KEY CHECK(id=1), offset INTEGER);
        INSERT OR IGNORE INTO cursor VALUES (1,0);
        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL, topic INTEGER NOT NULL,
            repo TEXT NOT NULL, name TEXT NOT NULL, thread TEXT, active INTEGER DEFAULT 1,
            archived INTEGER DEFAULT 0, removed INTEGER DEFAULT 0);
        CREATE UNIQUE INDEX IF NOT EXISTS selection ON rooms(owner,topic) WHERE active=1;
        CREATE TABLE IF NOT EXISTS prefs(owner INTEGER PRIMARY KEY, lang TEXT);
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT, room INTEGER REFERENCES rooms,
            action TEXT, prompt TEXT, state TEXT, created INTEGER DEFAULT (unixepoch()),
            phase TEXT DEFAULT '', result TEXT DEFAULT '', notified TEXT DEFAULT '',
            last_sent INTEGER DEFAULT 0, released INTEGER DEFAULT 0);
        CREATE UNIQUE INDEX IF NOT EXISTS busy ON tasks(room)
            WHERE state IN ('queued','running','pending');
        CREATE TABLE IF NOT EXISTS requests (
            nonce TEXT PRIMARY KEY, task INTEGER REFERENCES tasks, kind TEXT, description TEXT,
            options TEXT, expires INTEGER, answer TEXT, message INTEGER);
        CREATE TABLE IF NOT EXISTS buttons (
            nonce TEXT PRIMARY KEY, owner INTEGER, topic INTEGER, room INTEGER,
            cmd TEXT, expires INTEGER);
        CREATE TABLE IF NOT EXISTS progress (
            task INTEGER PRIMARY KEY REFERENCES tasks, message INTEGER, phase TEXT);
        CREATE TABLE IF NOT EXISTS publications (
            task INTEGER PRIMARY KEY REFERENCES tasks, pr INTEGER NOT NULL, sha TEXT NOT NULL,
            base TEXT NOT NULL, merged TEXT);
        CREATE TABLE IF NOT EXISTS imports (room INTEGER PRIMARY KEY REFERENCES rooms, sha TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS recovery (id INTEGER PRIMARY KEY CHECK(id=1), cutoff INTEGER NOT NULL);
        PRAGMA user_version=4;
        COMMIT;
    """)
    return db


def one(db, sql, *args):
    return db.execute(sql, args).fetchone()


def safe(text):
    return bool(text) and not SENSITIVE.search(text)


def visible(level, task):
    """Check current policy again at delivery, including after a service restart."""
    if level == "status-only" or not safe(task["result"]):
        return False
    return level == "full" or (level == "restricted" and task["released"] == 1)


def invalidate_restored_queue(db):
    """Call offline after restoring a matching queue and session snapshot."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "UPDATE tasks SET state='interrupted' WHERE state IN ('pending','queued','running','cancelling')"
        )
        db.execute("UPDATE tasks SET notified=state")
        db.execute("DELETE FROM buttons")
        db.execute("DELETE FROM requests")
        db.execute("DELETE FROM progress")
        db.execute("INSERT OR REPLACE INTO recovery VALUES(1,unixepoch())")


if __name__ == "__main__":
    if not QUEUE.is_file():
        raise SystemExit("Restore the queue before invalidating decisions")
    invalidate_restored_queue(database())
    print("Restored queue suspended and previous approvals invalidated")
