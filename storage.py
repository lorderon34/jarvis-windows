"""Local state. Personal text is protected by Windows DPAPI for the current user."""
import json
import os
import sqlite3
import threading
from pathlib import Path

import msvcrt
import win32crypt


def protect(value):
    raw = json.dumps(value, ensure_ascii=False).encode("utf8")
    return win32crypt.CryptProtectData(raw, "J.A.R.V.I.S.", None, None, None, 1)


def reveal(blob):
    if blob is None:
        return None
    return json.loads(win32crypt.CryptUnprotectData(blob, None, None, None, 1)[1])


class Store:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.guard = (self.directory / "instance.lock").open("a+b")
        self.guard.seek(0)
        try:
            msvcrt.locking(self.guard.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.guard.close()
            raise RuntimeError("Outra instância está usando este perfil.")
        self.db = sqlite3.connect(self.directory / "jarvis.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=FULL;
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS memory(id INTEGER PRIMARY KEY, body BLOB NOT NULL, vector BLOB);
        CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY, pair BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, at REAL NOT NULL, body BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, arg BLOB NOT NULL,
            due REAL NOT NULL, period REAL NOT NULL, priority INTEGER NOT NULL, state TEXT NOT NULL,
            attempt INTEGER NOT NULL DEFAULT 0, result BLOB);
        CREATE INDEX IF NOT EXISTS due_jobs ON jobs(state,due);
        """)

    def rows(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def write(self, sql, args=()):
        with self.lock, self.db:
            return self.db.execute(sql, args).lastrowid

    def get(self, key, default=None):
        rows = self.rows("SELECT v FROM kv WHERE k=?", (key,))
        return reveal(rows[0][0]) if rows else default

    def set(self, key, value):
        self.write("INSERT OR REPLACE INTO kv VALUES(?,?)", (key, protect(value)))

    def close(self):
        with self.lock:
            self.db.close()
            self.guard.close()

