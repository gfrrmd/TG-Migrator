"""Penyimpanan progres migrasi (SQLite) agar bisa lanjut setelah bot restart."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Optional

ACTIVE_STATUSES = ("queued", "running", "paused")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,
    chat_id         INTEGER NOT NULL,
    src_id          INTEGER NOT NULL,
    src_title       TEXT    NOT NULL DEFAULT '',
    dst_id          INTEGER NOT NULL,
    dst_title       TEXT    NOT NULL DEFAULT '',
    start_id        INTEGER NOT NULL DEFAULT 1,
    end_id          INTEGER,
    next_id         INTEGER NOT NULL DEFAULT 1,
    mode            TEXT    NOT NULL DEFAULT 'copy',
    remove_caption  INTEGER NOT NULL DEFAULT 0,
    status          TEXT    NOT NULL DEFAULT 'queued',
    copied          INTEGER NOT NULL DEFAULT 0,
    skipped         INTEGER NOT NULL DEFAULT 0,
    failed          INTEGER NOT NULL DEFAULT 0,
    status_msg_id   INTEGER,
    last_error      TEXT,
    created_at      REAL    NOT NULL,
    updated_at      REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_user   ON jobs (user_id, id);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs (status);
"""

COLUMNS = {
    "user_id", "chat_id", "src_id", "src_title", "dst_id", "dst_title", "start_id",
    "end_id", "next_id", "mode", "remove_caption", "status", "copied", "skipped",
    "failed", "status_msg_id", "last_error",
}


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ---------- tulis ----------
    def create_job(self, **f) -> int:
        now = time.time()
        cur = self.conn.execute(
            """INSERT INTO jobs (user_id, chat_id, src_id, src_title, dst_id, dst_title,
                                 start_id, end_id, next_id, mode, remove_caption, status,
                                 created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,'queued',?,?)""",
            (f["user_id"], f["chat_id"], f["src_id"], f["src_title"], f["dst_id"],
             f["dst_title"], f["start_id"], f["end_id"], f["start_id"], f["mode"],
             int(f["remove_caption"]), now, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def update(self, job_id: int, **fields) -> None:
        if not fields:
            return
        bad = set(fields) - COLUMNS
        if bad:
            raise ValueError(f"Kolom tidak dikenal: {bad}")
        sets = ", ".join(f"{k}=?" for k in fields) + ", updated_at=?"
        self.conn.execute(
            f"UPDATE jobs SET {sets} WHERE id=?", (*fields.values(), time.time(), job_id)
        )
        self.conn.commit()

    # ---------- baca ----------
    def _one(self, sql: str, args=()) -> Optional[dict]:
        row = self.conn.execute(sql, args).fetchone()
        return dict(row) if row else None

    def get_job(self, job_id: int) -> Optional[dict]:
        return self._one("SELECT * FROM jobs WHERE id=?", (job_id,))

    def active_job_for_user(self, user_id: int) -> Optional[dict]:
        q = ",".join("?" * len(ACTIVE_STATUSES))
        return self._one(
            f"SELECT * FROM jobs WHERE user_id=? AND status IN ({q}) ORDER BY id DESC LIMIT 1",
            (user_id, *ACTIVE_STATUSES),
        )

    def active_job_for_dest(self, dst_id: int) -> Optional[dict]:
        q = ",".join("?" * len(ACTIVE_STATUSES))
        return self._one(
            f"SELECT * FROM jobs WHERE dst_id=? AND status IN ({q}) ORDER BY id DESC LIMIT 1",
            (dst_id, *ACTIVE_STATUSES),
        )

    def last_job_for_user(self, user_id: int) -> Optional[dict]:
        return self._one("SELECT * FROM jobs WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,))

    def jobs_with_status(self, *statuses: str) -> list:
        q = ",".join("?" * len(statuses))
        rows = self.conn.execute(f"SELECT * FROM jobs WHERE status IN ({q})", statuses).fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> dict:
        by_status = {
            r["status"]: r["n"]
            for r in self.conn.execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")
        }
        total = self.conn.execute("SELECT COALESCE(SUM(copied),0) AS c FROM jobs").fetchone()["c"]
        users = self.conn.execute("SELECT COUNT(DISTINCT user_id) AS u FROM jobs").fetchone()["u"]
        return {"by_status": by_status, "total_copied": total, "users": users}
