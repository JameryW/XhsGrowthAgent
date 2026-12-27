"""Dual-backend storage for 4D Growth Scorecard snapshots & periodic reviews (M4-1)."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.db.pool import get_pool, is_pool_ready

__all__ = [
    "_reset_memory_store",
    "delete_person_growth_records",
    "ensure_tables",
    "insert_periodic_review",
    "insert_scorecard_snapshot",
    "list_periodic_reviews",
    "list_scorecard_snapshots",
    "new_review_id",
    "new_snapshot_id",
]

_mem_lock = asyncio.Lock()
_mem_snapshots: dict[str, dict[str, Any]] = {}
_mem_reviews: dict[str, dict[str, Any]] = {}


def _reset_memory_store() -> None:
    _mem_snapshots.clear()
    _mem_reviews.clear()


def new_snapshot_id() -> str:
    return f"snap_{uuid.uuid4().hex[:16]}"


def new_review_id() -> str:
    return f"rev_{uuid.uuid4().hex[:16]}"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


async def ensure_tables() -> None:
    if not is_pool_ready():
        return
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS growth_scorecard_snapshots (
                snapshot_id TEXT PRIMARY KEY,
                person_id TEXT NOT NULL,
                owner_user_id TEXT NOT NULL,
                period_days INTEGER NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS periodic_growth_reviews (
                review_id TEXT PRIMARY KEY,
                person_id TEXT NOT NULL,
                owner_user_id TEXT NOT NULL,
                period_days INTEGER NOT NULL,
                snapshot_id TEXT NOT NULL DEFAULT '',
                markdown_brief TEXT NOT NULL DEFAULT '',
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


async def insert_scorecard_snapshot(record: dict[str, Any]) -> dict[str, Any]:
    stored = dict(record)
    stored.setdefault("snapshot_id", new_snapshot_id())
    stored.setdefault("created_at", _now_iso())
    if not is_pool_ready():
        async with _mem_lock:
            _mem_snapshots[str(stored["snapshot_id"])] = stored
            return dict(stored)
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO growth_scorecard_snapshots
                (snapshot_id, person_id, owner_user_id, period_days, payload_json, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                str(stored["snapshot_id"]),
                str(stored["person_id"]),
                str(stored["owner_user_id"]),
                int(stored.get("period_days", 7)),
                _dump(stored),
                str(stored["created_at"]),
            ),
        )
    return dict(stored)


async def list_scorecard_snapshots(
    owner_user_id: str,
    *,
    limit: int = 50,
) -> list[dict[str, Any]]:
    owner = (owner_user_id or "").strip()
    if not owner:
        return []
    bounded = max(1, min(200, int(limit)))
    if not is_pool_ready():
        rows = [
            dict(item)
            for item in _mem_snapshots.values()
            if str(item.get("owner_user_id", "")) == owner
        ]
        rows.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
        return rows[:bounded]
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT payload_json FROM growth_scorecard_snapshots "
            "WHERE owner_user_id = %s ORDER BY created_at DESC LIMIT %s",
            (owner, bounded),
        )
        db_rows = await cur.fetchall()
    return [dict(json.loads(str(r[0]))) for r in db_rows]


async def insert_periodic_review(record: dict[str, Any]) -> dict[str, Any]:
    stored = dict(record)
    stored.setdefault("review_id", new_review_id())
    stored.setdefault("created_at", _now_iso())
    if not is_pool_ready():
        async with _mem_lock:
            _mem_reviews[str(stored["review_id"])] = stored
            return dict(stored)
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO periodic_growth_reviews
                (review_id, person_id, owner_user_id, period_days, snapshot_id,
                 markdown_brief, payload_json, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                str(stored["review_id"]),
                str(stored["person_id"]),
                str(stored["owner_user_id"]),
                int(stored.get("period_days", 7)),
                str(stored.get("snapshot_id", "")),
                str(stored.get("markdown_brief", "")),
                _dump(stored),
                str(stored["created_at"]),
            ),
        )
    return dict(stored)


async def list_periodic_reviews(
    owner_user_id: str,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    owner = (owner_user_id or "").strip()
    if not owner:
        return []
    bounded = max(1, min(100, int(limit)))
    if not is_pool_ready():
        rows = [
            dict(item)
            for item in _mem_reviews.values()
            if str(item.get("owner_user_id", "")) == owner
        ]
        rows.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
        return rows[:bounded]
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT payload_json FROM periodic_growth_reviews "
            "WHERE owner_user_id = %s ORDER BY created_at DESC LIMIT %s",
            (owner, bounded),
        )
        db_rows = await cur.fetchall()
    return [dict(json.loads(str(r[0]))) for r in db_rows]


async def delete_person_growth_records(person_id: str, *, owner_user_id: str) -> int:
    """Delete all scorecard snapshots and periodic reviews owned by ``person_id``."""
    pid = (person_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not pid or not owner:
        return 0
    if not is_pool_ready():
        removed = 0
        async with _mem_lock:
            for sid in [
                k
                for k, v in _mem_snapshots.items()
                if str(v.get("person_id", "")) == pid
                and str(v.get("owner_user_id", "")) == owner
            ]:
                del _mem_snapshots[sid]
                removed += 1
            for rid in [
                k
                for k, v in _mem_reviews.items()
                if str(v.get("person_id", "")) == pid
                and str(v.get("owner_user_id", "")) == owner
            ]:
                del _mem_reviews[rid]
                removed += 1
        return removed
    pool = get_pool()
    async with pool.connection() as conn:
        c1 = await conn.execute(
            "DELETE FROM periodic_growth_reviews WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
        c2 = await conn.execute(
            "DELETE FROM growth_scorecard_snapshots WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
    return int((c1.rowcount or 0) + (c2.rowcount or 0))
