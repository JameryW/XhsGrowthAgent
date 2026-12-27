"""Channel metric snapshot persistence (M11)."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from backend.db.pool import get_pool, is_pool_ready

__all__ = [
    "ChannelMetricSnapshot",
    "ensure_tables",
    "insert_metric_snapshot",
    "list_metric_snapshots",
]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class ChannelMetricSnapshot(BaseModel):
    snapshot_id: str = Field(default_factory=lambda: f"cmet_{uuid.uuid4().hex[:16]}")
    owner_user_id: str
    person_id: str = ""
    channel_id: str
    platform: str
    has_data: bool = False
    impressions: int | None = None
    engagements: int | None = None
    saves_or_shares: int | None = None
    conversions: int | None = None
    cursor: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)
    captured_at: str = Field(default_factory=_now_iso)


_mem_snapshots: dict[str, ChannelMetricSnapshot] = {}
_mem_lock = asyncio.Lock()


def _reset_memory_store() -> None:
    _mem_snapshots.clear()


_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS channel_metric_snapshots (
    snapshot_id   TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    person_id     TEXT NOT NULL DEFAULT '',
    channel_id    TEXT NOT NULL,
    platform      TEXT NOT NULL,
    captured_at   TEXT NOT NULL,
    payload_json  TEXT NOT NULL
);
"""

_CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_channel_metric_snapshots_owner
    ON channel_metric_snapshots (owner_user_id, captured_at DESC);
"""


async def ensure_tables() -> None:
    if not is_pool_ready():
        return
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(_CREATE_SQL)
        await conn.execute(_CREATE_INDEX_SQL)


async def insert_metric_snapshot(snapshot: ChannelMetricSnapshot) -> ChannelMetricSnapshot:
    if not is_pool_ready():
        async with _mem_lock:
            _mem_snapshots[snapshot.snapshot_id] = snapshot
            return snapshot
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO channel_metric_snapshots (
                snapshot_id, owner_user_id, person_id, channel_id,
                platform, captured_at, payload_json
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                snapshot.snapshot_id,
                snapshot.owner_user_id,
                snapshot.person_id,
                snapshot.channel_id,
                snapshot.platform,
                snapshot.captured_at,
                json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False),
            ),
        )
    return snapshot


async def list_metric_snapshots(
    owner_user_id: str,
    *,
    channel_id: str | None = None,
    limit: int = 50,
) -> list[ChannelMetricSnapshot]:
    owner = (owner_user_id or "").strip()
    if not owner:
        return []
    bounded = max(1, min(200, int(limit)))
    if not is_pool_ready():
        rows = [
            item
            for item in _mem_snapshots.values()
            if item.owner_user_id == owner and (channel_id is None or item.channel_id == channel_id)
        ]
        rows.sort(key=lambda item: (item.captured_at, item.snapshot_id), reverse=True)
        return rows[:bounded]
    clauses = ["owner_user_id = %s"]
    params: list[Any] = [owner]
    if channel_id is not None:
        clauses.append("channel_id = %s")
        params.append(channel_id)
    params.append(bounded)
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT payload_json FROM channel_metric_snapshots "
            f"WHERE {' AND '.join(clauses)} ORDER BY captured_at DESC, snapshot_id DESC LIMIT %s",
            params,
        )
        rows = await cur.fetchall()
    return [ChannelMetricSnapshot.model_validate_json(str(row[0])) for row in rows]
