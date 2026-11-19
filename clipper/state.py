"""Merkt sich, was schon verarbeitet wurde (SQLite), damit nichts doppelt kommt."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path


class State:
    def __init__(self, data_dir: Path):
        self.db = sqlite3.connect(Path(data_dir) / "state.sqlite3")
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS seen (source_id TEXT PRIMARY KEY, ts TEXT);
            CREATE TABLE IF NOT EXISTS clips (path TEXT PRIMARY KEY, source_id TEXT, creator TEXT,
                                              status TEXT, ts TEXT);
            CREATE TABLE IF NOT EXISTS facecam (creator TEXT PRIMARY KEY, box TEXT);
            """
        )

    def is_seen(self, source_id: str) -> bool:
        return self.db.execute("SELECT 1 FROM seen WHERE source_id=?", (source_id,)).fetchone() is not None

    def mark_seen(self, source_id: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO seen VALUES (?, ?)", (source_id, _now()))
        self.db.commit()

    def add_clip(self, path: Path, source_id: str, creator: str, status: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO clips VALUES (?,?,?,?,?)",
                        (str(path), source_id, creator, status, _now()))
        self.db.commit()

    def clips_today(self) -> int:
        today = dt.date.today().isoformat()
        row = self.db.execute("SELECT COUNT(*) FROM clips WHERE ts LIKE ? AND status='ready'",
                              (today + "%",)).fetchone()
        return int(row[0])

    def get_facecam(self, creator: str):
        row = self.db.execute("SELECT box FROM facecam WHERE creator=?", (creator,)).fetchone()
        return json.loads(row[0]) if row else "unknown"

    def set_facecam(self, creator: str, box) -> None:
        self.db.execute("INSERT OR REPLACE INTO facecam VALUES (?, ?)", (creator, json.dumps(box)))
        self.db.commit()


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")
