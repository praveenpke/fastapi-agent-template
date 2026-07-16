"""Lightweight session index stored alongside LangGraph checkpoints.

LangGraph's checkpointer persists per-thread state, but listing threads (with
titles and timestamps) is an application concern - this table provides it.
It shares the aiosqlite connection with the checkpointer, so all writes go
through one serialized connection.
"""

from __future__ import annotations

from datetime import UTC, datetime

import aiosqlite

_MAX_TITLE_LEN = 80


class SessionStore:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    async def setup(self) -> None:
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New chat',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        await self._conn.commit()

    async def touch(self, session_id: str, title_seed: str | None = None) -> None:
        """Create the session on first use; bump updated_at on every use."""
        now = datetime.now(UTC).isoformat()
        title = _make_title(title_seed)
        await self._conn.execute(
            """
            INSERT INTO sessions (id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET updated_at = excluded.updated_at
            """,
            (session_id, title, now, now),
        )
        await self._conn.commit()

    async def get(self, session_id: str) -> dict | None:
        cursor = await self._conn.execute(
            "SELECT id, title, created_at, updated_at FROM sessions WHERE id = ?",
            (session_id,),
        )
        row = await cursor.fetchone()
        return _row_to_dict(row) if row else None

    async def list(self) -> list[dict]:
        cursor = await self._conn.execute(
            "SELECT id, title, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
        )
        rows = await cursor.fetchall()
        return [_row_to_dict(row) for row in rows]


def _make_title(seed: str | None) -> str:
    if not seed:
        return "New chat"
    title = " ".join(seed.split())
    if len(title) > _MAX_TITLE_LEN:
        title = title[: _MAX_TITLE_LEN - 1] + "…"
    return title or "New chat"


def _row_to_dict(row) -> dict:
    return {"id": row[0], "title": row[1], "created_at": row[2], "updated_at": row[3]}
