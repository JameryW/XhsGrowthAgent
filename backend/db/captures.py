"""Capture Inbox persistence (Postgres + process-memory dual backend, M1-2)."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from backend.db.pool import get_pool, is_pool_ready

__all__ = [
    "CaptureItem",
    "CapturePrivacy",
    "CaptureSourceKind",
    "CaptureStatus",
    "delete_capture_item",
    "ensure_tables",
    "get_capture_item",
    "insert_capture_item",
    "list_capture_items",
    "update_capture_item",
]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class CaptureSourceKind(StrEnum):
    NOTE = "note"
    URL = "url"
    CONVERSATION = "conversation"
    REFLECTION = "reflection"
    CODE = "code"
    RSS = "rss"


class CaptureStatus(StrEnum):
    INBOX = "inbox"
    DISTILLED = "distilled"
    ARCHIVED = "archived"


class CapturePrivacy(StrEnum):
    PUBLIC = "public"
    UNLISTED = "unlisted"
    PRIVATE = "private"


class CaptureItem(BaseModel):
    """One captured thought, note, URL, conversation, code excerpt, or RSS item."""

    capture_id: str = Field(min_length=1, max_length=64)
    person_id: str = Field(min_length=1, max_length=64)
    owner_user_id: str = Field(min_length=1, max_length=128)
    account_id: str = Field(default="", max_length=128)
    source_kind: CaptureSourceKind = CaptureSourceKind.NOTE
    title: str = Field(default="", max_length=300)
    content: str = Field(min_length=1, max_length=50000)
    source_ref: str = Field(default="", max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=50)
    privacy_level: CapturePrivacy = CapturePrivacy.PRIVATE
    trust_class: str = Field(default="external_document", max_length=40)
    verified: bool = False
    source_version: str = Field(default="v1", max_length=64)
    ttl_seconds: int | None = Field(default=None, ge=0)
    status: CaptureStatus = CaptureStatus.INBOX
    distilled_card: dict[str, Any] | None = None
    created_at: str = Field(default_factory=_now_iso)
    updated_at: str = Field(default_factory=_now_iso)


_mem_captures: dict[str, CaptureItem] = {}
_mem_lock = asyncio.Lock()


def _reset_memory_store() -> None:
    _mem_captures.clear()


_CREATE_CAPTURES_SQL = """
CREATE TABLE IF NOT EXISTS capture_items (
    capture_id    TEXT PRIMARY KEY,
    person_id     TEXT NOT NULL,
    owner_user_id TEXT NOT NULL,
    account_id    TEXT NOT NULL DEFAULT '',
    source_kind   TEXT NOT NULL,
    status        TEXT NOT NULL,
    payload_json  TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
"""

_CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_capture_items_owner_status
    ON capture_items (owner_user_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_capture_items_person
    ON capture_items (person_id, created_at DESC);
"""


async def ensure_tables() -> None:
    if not is_pool_ready():
        return
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(_CREATE_CAPTURES_SQL)
        await conn.execute(_CREATE_INDEX_SQL)


def new_capture_id() -> str:
    return f"cap_{uuid.uuid4().hex[:16]}"


def _dump(item: CaptureItem) -> str:
    return json.dumps(item.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))


def _from_row(row: Any) -> CaptureItem:
    raw = row["payload_json"] if isinstance(row, dict) else row[0]
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", errors="replace")
    return CaptureItem.model_validate_json(str(raw))


async def insert_capture_item(item: CaptureItem) -> CaptureItem:
    if not is_pool_ready():
        async with _mem_lock:
            _mem_captures[item.capture_id] = item
            return item
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO capture_items (
                capture_id, person_id, owner_user_id, account_id,
                source_kind, status, payload_json, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                item.capture_id,
                item.person_id,
                item.owner_user_id,
                item.account_id,
                item.source_kind.value,
                item.status.value,
                _dump(item),
                item.created_at,
                item.updated_at,
            ),
        )
    return item


async def get_capture_item(
    capture_id: str,
    *,
    owner_user_id: str,
) -> CaptureItem | None:
    cid = (capture_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not cid or not owner:
        return None
    if not is_pool_ready():
        item = _mem_captures.get(cid)
        return item if item is not None and item.owner_user_id == owner else None
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT payload_json FROM capture_items "
            "WHERE capture_id = %s AND owner_user_id = %s",
            (cid, owner),
        )
        row = await cur.fetchone()
    return _from_row(row) if row else None


async def list_capture_items(
    owner_user_id: str,
    *,
    person_id: str | None = None,
    status: CaptureStatus | None = None,
    source_kind: CaptureSourceKind | None = None,
    tag: str | None = None,
    query: str | None = None,
    limit: int = 50,
) -> list[CaptureItem]:
    owner = (owner_user_id or "").strip()
    if not owner:
        return []
    bounded = max(1, min(200, int(limit)))
    tag_filter = (tag or "").strip().lower()
    q_filter = (query or "").strip().lower()

    if not is_pool_ready():
        items = [
            it
            for it in _mem_captures.values()
            if it.owner_user_id == owner
            and (person_id is None or it.person_id == person_id)
            and (status is None or it.status is status)
            and (source_kind is None or it.source_kind is source_kind)
            and (not tag_filter or any(t.lower() == tag_filter for t in it.tags))
            and (
                not q_filter
                or q_filter in it.title.lower()
                or q_filter in it.content.lower()
            )
        ]
        items.sort(key=lambda x: (x.created_at, x.capture_id), reverse=True)
        return items[:bounded]

    clauses = ["owner_user_id = %s"]
    params: list[Any] = [owner]
    if person_id is not None:
        clauses.append("person_id = %s")
        params.append(person_id)
    if status is not None:
        clauses.append("status = %s")
        params.append(status.value)
    if source_kind is not None:
        clauses.append("source_kind = %s")
        params.append(source_kind.value)

    sql = (
        f"SELECT payload_json FROM capture_items WHERE {' AND '.join(clauses)} "
        "ORDER BY created_at DESC, capture_id DESC LIMIT %s"
    )
    params.append(max(bounded, 200))
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(sql, params)
        rows = await cur.fetchall()
    parsed = [_from_row(r) for r in rows]
    if tag_filter:
        parsed = [it for it in parsed if any(t.lower() == tag_filter for t in it.tags)]
    if q_filter:
        parsed = [
            it for it in parsed if q_filter in it.title.lower() or q_filter in it.content.lower()
        ]
    return parsed[:bounded]


async def update_capture_item(
    capture_id: str,
    *,
    owner_user_id: str,
    title: str | None = None,
    content: str | None = None,
    tags: Sequence[str] | None = None,
    privacy_level: CapturePrivacy | None = None,
    status: CaptureStatus | None = None,
    distilled_card: Mapping[str, Any] | None = None,
) -> CaptureItem | None:
    existing = await get_capture_item(capture_id, owner_user_id=owner_user_id)
    if existing is None:
        return None
    now = _now_iso()
    updates: dict[str, Any] = {"updated_at": now}
    if title is not None:
        updates["title"] = title.strip()
    if content is not None:
        updates["content"] = content.strip()
    if tags is not None:
        updates["tags"] = list(dict.fromkeys(str(t).strip() for t in tags if str(t).strip()))
    if privacy_level is not None:
        updates["privacy_level"] = privacy_level
    if status is not None:
        updates["status"] = status
    if distilled_card is not None:
        updates["distilled_card"] = dict(distilled_card)
    updated = existing.model_copy(update=updates)

    if not is_pool_ready():
        async with _mem_lock:
            _mem_captures[updated.capture_id] = updated
            return updated

    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            UPDATE capture_items
            SET status = %s, payload_json = %s, updated_at = %s
            WHERE capture_id = %s AND owner_user_id = %s
            """,
            (updated.status.value, _dump(updated), now, updated.capture_id, owner_user_id),
        )
    return updated


async def delete_capture_item(capture_id: str, *, owner_user_id: str) -> bool:
    cid = (capture_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not cid or not owner:
        return False
    if not is_pool_ready():
        async with _mem_lock:
            existing = _mem_captures.get(cid)
            if existing is None or existing.owner_user_id != owner:
                return False
            del _mem_captures[cid]
            return True
    pool = get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            "DELETE FROM capture_items WHERE capture_id = %s AND owner_user_id = %s",
            (cid, owner),
        )
    return cur.rowcount == 1


async def delete_person_captures(person_id: str, *, owner_user_id: str) -> int:
    """Delete every capture owned by ``person_id`` (memory or Postgres)."""
    pid = (person_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not pid or not owner:
        return 0
    if not is_pool_ready():
        removed = 0
        async with _mem_lock:
            for cid in [
                k
                for k, v in _mem_captures.items()
                if v.person_id == pid and v.owner_user_id == owner
            ]:
                del _mem_captures[cid]
                removed += 1
        return removed
    pool = get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            "DELETE FROM capture_items WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
    return int(cur.rowcount or 0)
