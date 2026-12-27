"""CanonicalAsset & ChannelDistributionRun dual-backend persistence (M2-3)."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.channels.protocol import CanonicalAsset
from backend.db.pool import get_pool, is_pool_ready

__all__ = [
    "ChannelDistributionRun",
    "DistributionStatus",
    "ensure_tables",
    "get_canonical_asset",
    "get_distribution_run",
    "insert_canonical_asset",
    "insert_distribution_run",
    "list_canonical_assets",
    "list_distribution_runs",
    "new_asset_id",
    "new_run_id",
    "update_distribution_run",
]

DistributionStatus = Literal[
    "draft",
    "approved",
    "rejected",
    "published",
    "failed",
    "unknown",
]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def new_asset_id() -> str:
    return f"ast_{uuid.uuid4().hex[:16]}"


def new_run_id() -> str:
    return f"drun_{uuid.uuid4().hex[:16]}"


class ChannelDistributionRun(BaseModel):
    """Isolated per-channel adaptation, review, and publication record."""

    run_id: str = Field(min_length=1, max_length=64)
    asset_id: str = Field(min_length=1, max_length=64)
    person_id: str = Field(min_length=1, max_length=64)
    owner_user_id: str = Field(min_length=1, max_length=128)
    channel_id: str = Field(min_length=1, max_length=64)
    platform: str = Field(min_length=1, max_length=40)
    thread_id: str = Field(default="", max_length=128)
    draft: dict[str, Any] = Field(default_factory=dict)
    compliance: dict[str, Any] = Field(default_factory=dict)
    effect_key: str = Field(default="", max_length=64)
    status: DistributionStatus = "draft"
    review_note: str = Field(default="", max_length=1000)
    publish_result: dict[str, Any] = Field(default_factory=dict)
    latency_ms: float = 0.0
    created_at: str = Field(default_factory=_now_iso)
    updated_at: str = Field(default_factory=_now_iso)


_mem_assets: dict[str, CanonicalAsset] = {}
_mem_runs: dict[str, ChannelDistributionRun] = {}
_mem_lock = asyncio.Lock()


def _reset_memory_store() -> None:
    _mem_assets.clear()
    _mem_runs.clear()


_CREATE_ASSETS_SQL = """
CREATE TABLE IF NOT EXISTS canonical_assets (
    asset_id      TEXT PRIMARY KEY,
    person_id     TEXT NOT NULL,
    owner_user_id TEXT NOT NULL,
    account_id    TEXT NOT NULL DEFAULT '',
    version       INTEGER NOT NULL DEFAULT 1,
    payload_json  TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
"""

_CREATE_RUNS_SQL = """
CREATE TABLE IF NOT EXISTS channel_distribution_runs (
    run_id        TEXT PRIMARY KEY,
    asset_id      TEXT NOT NULL,
    person_id     TEXT NOT NULL,
    owner_user_id TEXT NOT NULL,
    channel_id    TEXT NOT NULL,
    platform      TEXT NOT NULL,
    status        TEXT NOT NULL,
    payload_json  TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
"""

_CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_canonical_assets_owner
    ON canonical_assets (owner_user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_channel_runs_asset
    ON channel_distribution_runs (asset_id, owner_user_id, created_at DESC);
"""


async def ensure_tables() -> None:
    if not is_pool_ready():
        return
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(_CREATE_ASSETS_SQL)
        await conn.execute(_CREATE_RUNS_SQL)
        await conn.execute(_CREATE_INDEX_SQL)


def _dump(model: BaseModel) -> str:
    return json.dumps(model.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))


async def insert_canonical_asset(asset: CanonicalAsset) -> CanonicalAsset:
    if not is_pool_ready():
        async with _mem_lock:
            _mem_assets[asset.asset_id] = asset
            return asset
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO canonical_assets (
                asset_id, person_id, owner_user_id, account_id,
                version, payload_json, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                asset.asset_id,
                asset.person_id,
                asset.owner_user_id,
                asset.account_id,
                asset.version,
                _dump(asset),
                asset.created_at,
                asset.updated_at,
            ),
        )
    return asset


async def get_canonical_asset(
    asset_id: str,
    *,
    owner_user_id: str,
) -> CanonicalAsset | None:
    aid = (asset_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not aid or not owner:
        return None
    if not is_pool_ready():
        row = _mem_assets.get(aid)
        return row if row is not None and row.owner_user_id == owner else None
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT payload_json FROM canonical_assets WHERE asset_id = %s AND owner_user_id = %s",
            (aid, owner),
        )
        fetched = await cur.fetchone()
    return CanonicalAsset.model_validate_json(str(fetched[0])) if fetched else None


async def list_canonical_assets(
    owner_user_id: str,
    *,
    person_id: str | None = None,
    limit: int = 50,
) -> list[CanonicalAsset]:
    owner = (owner_user_id or "").strip()
    if not owner:
        return []
    bounded = max(1, min(200, int(limit)))
    if not is_pool_ready():
        rows = [
            a
            for a in _mem_assets.values()
            if a.owner_user_id == owner and (person_id is None or a.person_id == person_id)
        ]
        rows.sort(key=lambda a: (a.created_at, a.asset_id), reverse=True)
        return rows[:bounded]
    clauses = ["owner_user_id = %s"]
    params: list[Any] = [owner]
    if person_id is not None:
        clauses.append("person_id = %s")
        params.append(person_id)
    params.append(bounded)
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"SELECT payload_json FROM canonical_assets WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at DESC, asset_id DESC LIMIT %s",
            params,
        )
        fetched = await cur.fetchall()
    return [CanonicalAsset.model_validate_json(str(r[0])) for r in fetched]


async def insert_distribution_run(run: ChannelDistributionRun) -> ChannelDistributionRun:
    if not is_pool_ready():
        async with _mem_lock:
            _mem_runs[run.run_id] = run
            return run
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO channel_distribution_runs (
                run_id, asset_id, person_id, owner_user_id, channel_id,
                platform, status, payload_json, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                run.run_id,
                run.asset_id,
                run.person_id,
                run.owner_user_id,
                run.channel_id,
                run.platform,
                run.status,
                _dump(run),
                run.created_at,
                run.updated_at,
            ),
        )
    return run


async def get_distribution_run(
    run_id: str,
    *,
    owner_user_id: str,
) -> ChannelDistributionRun | None:
    rid = (run_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not rid or not owner:
        return None
    if not is_pool_ready():
        row = _mem_runs.get(rid)
        return row if row is not None and row.owner_user_id == owner else None
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT payload_json FROM channel_distribution_runs "
            "WHERE run_id = %s AND owner_user_id = %s",
            (rid, owner),
        )
        fetched = await cur.fetchone()
    return ChannelDistributionRun.model_validate_json(str(fetched[0])) if fetched else None


async def list_distribution_runs(
    owner_user_id: str,
    *,
    asset_id: str | None = None,
    limit: int = 100,
) -> list[ChannelDistributionRun]:
    owner = (owner_user_id or "").strip()
    if not owner:
        return []
    bounded = max(1, min(200, int(limit)))
    if not is_pool_ready():
        rows = [
            r
            for r in _mem_runs.values()
            if r.owner_user_id == owner and (asset_id is None or r.asset_id == asset_id)
        ]
        rows.sort(key=lambda r: (r.created_at, r.run_id), reverse=True)
        return rows[:bounded]
    clauses = ["owner_user_id = %s"]
    params: list[Any] = [owner]
    if asset_id is not None:
        clauses.append("asset_id = %s")
        params.append(asset_id)
    params.append(bounded)
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"SELECT payload_json FROM channel_distribution_runs WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at DESC, run_id DESC LIMIT %s",
            params,
        )
        fetched = await cur.fetchall()
    return [ChannelDistributionRun.model_validate_json(str(r[0])) for r in fetched]


async def update_distribution_run(
    run_id: str,
    *,
    owner_user_id: str,
    status: DistributionStatus | None = None,
    review_note: str | None = None,
    effect_key: str | None = None,
    publish_result: Mapping[str, Any] | None = None,
) -> ChannelDistributionRun | None:
    existing = await get_distribution_run(run_id, owner_user_id=owner_user_id)
    if existing is None:
        return None
    now = _now_iso()
    updates: dict[str, Any] = {"updated_at": now}
    if status is not None:
        updates["status"] = status
    if review_note is not None:
        updates["review_note"] = review_note
    if effect_key is not None:
        updates["effect_key"] = effect_key
    if publish_result is not None:
        updates["publish_result"] = dict(publish_result)
    updated = existing.model_copy(update=updates)

    if not is_pool_ready():
        async with _mem_lock:
            _mem_runs[updated.run_id] = updated
            return updated

    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            UPDATE channel_distribution_runs
            SET status = %s, payload_json = %s, updated_at = %s
            WHERE run_id = %s AND owner_user_id = %s
            """,
            (updated.status, _dump(updated), now, updated.run_id, owner_user_id),
        )
    return updated


async def delete_channel_canonical_data(
    person_id: str,
    channel_id: str,
    *,
    owner_user_id: str,
) -> int:
    """Delete distribution runs scoped to a single channel (retaining canonical assets)."""
    pid = (person_id or "").strip()
    cid = (channel_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not pid or not cid or not owner:
        return 0
    if not is_pool_ready():
        removed = 0
        async with _mem_lock:
            for rid in [
                k
                for k, v in _mem_runs.items()
                if v.person_id == pid and v.channel_id == cid and v.owner_user_id == owner
            ]:
                del _mem_runs[rid]
                removed += 1
        return removed
    pool = get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            "DELETE FROM channel_distribution_runs "
            "WHERE person_id = %s AND channel_id = %s AND owner_user_id = %s",
            (pid, cid, owner),
        )
    return int(cur.rowcount or 0)


async def delete_person_canonical_assets(person_id: str, *, owner_user_id: str) -> int:
    """Delete all canonical assets and distribution runs owned by ``person_id``."""
    pid = (person_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not pid or not owner:
        return 0
    if not is_pool_ready():
        removed = 0
        async with _mem_lock:
            for rid in [
                k
                for k, v in _mem_runs.items()
                if v.person_id == pid and v.owner_user_id == owner
            ]:
                del _mem_runs[rid]
                removed += 1
            for aid in [
                k
                for k, v in _mem_assets.items()
                if v.person_id == pid and v.owner_user_id == owner
            ]:
                del _mem_assets[aid]
                removed += 1
        return removed
    pool = get_pool()
    async with pool.connection() as conn:
        c1 = await conn.execute(
            "DELETE FROM channel_distribution_runs WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
        c2 = await conn.execute(
            "DELETE FROM canonical_assets WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
    return int((c1.rowcount or 0) + (c2.rowcount or 0))
