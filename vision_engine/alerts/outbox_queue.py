from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class LocalEventQueue:
    """Durable SQLite outbox queue for candidate events when backend/network is unavailable."""

    def __init__(self, db_path: Path, max_rows: int = 1000) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._max_rows = max(10, max_rows)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self._db_path), check_same_thread=False)

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS event_outbox (
                    event_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def enqueue(self, event_id: str, payload: dict[str, Any]) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO event_outbox (event_id, payload_json, status, attempts, created_at)
                VALUES (?, ?, 'pending', 0, ?)
                """,
                (event_id, json.dumps(payload), now_iso),
            )
            conn.execute(
                """
                DELETE FROM event_outbox WHERE event_id IN (
                    SELECT event_id FROM event_outbox
                    ORDER BY created_at DESC
                    LIMIT -1 OFFSET ?
                )
                """,
                (self._max_rows,),
            )
            conn.commit()

    def fetch_pending(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT event_id, payload_json, attempts
                FROM event_outbox
                WHERE status = 'pending'
                ORDER BY created_at ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {"event_id": r[0], "payload": json.loads(r[1]), "attempts": r[2]}
            for r in rows
        ]

    def mark_sent(self, event_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE event_outbox SET status = 'sent' WHERE event_id = ?", (event_id,))
            conn.commit()

    def count_pending(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM event_outbox WHERE status = 'pending'").fetchone()
            return int(row[0]) if row else 0
