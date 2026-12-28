"""Personal Identity & Channel Binding persistence (Postgres + process-memory).

Decouples the durable human subject (``person_id``) from operational platform
accounts (``ChannelBinding`` rows with ``channel_id``, ``platform``, and
``account_ref``). Existing Xiaohongshu ``AccountRow`` entries map idempotently
to ``platform="xhs"`` bindings so ``/api/accounts`` remains backward-compatible.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from backend.db.pool import get_pool, is_pool_ready

__all__ = [
    "ChannelBindingRow",
    "PersonalIdentityRow",
    "bind_channel",
    "ensure_personal_identity_for_owner",
    "ensure_tables",
    "get_channel_binding",
    "get_personal_identity",
    "get_personal_identity_by_owner",
    "list_channel_bindings",
    "list_personal_identities",
    "sync_xhs_account_bindings",
    "unbind_channel",
    "update_channel_binding",
    "update_personal_identity",
]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


_SECRET_CONFIG_KEYS = {
    "access_token",
    "oauth2_access_token",
    "api_token",
    "refresh_token",
    "app_secret",
    "secret",
    "password",
    "authorization",
}
_SECRET_CONFIG_SUFFIXES = ("_secret", "_password", "_token")


def _public_channel_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Never expose credential material through API/archive serialization."""
    public: dict[str, Any] = {}
    for key, value in config.items():
        lower = str(key).lower()
        if lower in _SECRET_CONFIG_KEYS or lower.endswith(_SECRET_CONFIG_SUFFIXES):
            public[str(key)] = "***" if value not in (None, "") else ""
        else:
            public[str(key)] = value
    return public


@dataclass(frozen=True)
class PersonalIdentityRow:
    person_id: str
    owner_user_id: str
    display_name: str
    bio: str = ""
    primary_language: str = "zh-CN"
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "person_id": self.person_id,
            "owner_user_id": self.owner_user_id,
            "display_name": self.display_name,
            "bio": self.bio,
            "primary_language": self.primary_language,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class ChannelBindingRow:
    channel_id: str
    person_id: str
    owner_user_id: str
    platform: str
    account_ref: str
    display_name: str
    scopes: tuple[str, ...] = ()
    config: dict[str, Any] = field(default_factory=dict)
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "person_id": self.person_id,
            "owner_user_id": self.owner_user_id,
            "platform": self.platform,
            "account_ref": self.account_ref,
            "display_name": self.display_name,
            "scopes": list(self.scopes),
            "config": _public_channel_config(self.config),
            "is_active": self.is_active,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


_mem_identities: dict[str, PersonalIdentityRow] = {}
_mem_owner_index: dict[str, str] = {}
_mem_channels: dict[str, ChannelBindingRow] = {}
_mem_lock = asyncio.Lock()


def _reset_memory_store() -> None:
    """Clear process-memory store for isolated tests."""
    _mem_identities.clear()
    _mem_owner_index.clear()
    _mem_channels.clear()


_CREATE_IDENTITIES_SQL = """
CREATE TABLE IF NOT EXISTS personal_identities (
    person_id        TEXT PRIMARY KEY,
    owner_user_id    TEXT NOT NULL UNIQUE,
    display_name     TEXT NOT NULL DEFAULT '',
    bio              TEXT NOT NULL DEFAULT '',
    primary_language TEXT NOT NULL DEFAULT 'zh-CN',
    created_at       TEXT NOT NULL DEFAULT '',
    updated_at       TEXT NOT NULL DEFAULT ''
);
"""

_CREATE_CHANNELS_SQL = """
CREATE TABLE IF NOT EXISTS channel_bindings (
    channel_id    TEXT PRIMARY KEY,
    person_id     TEXT NOT NULL REFERENCES personal_identities(person_id) ON DELETE CASCADE,
    owner_user_id TEXT NOT NULL,
    platform      TEXT NOT NULL,
    account_ref   TEXT NOT NULL,
    display_name  TEXT NOT NULL DEFAULT '',
    scopes_json   TEXT NOT NULL DEFAULT '[]',
    config_json   TEXT NOT NULL DEFAULT '{}',
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TEXT NOT NULL DEFAULT '',
    updated_at    TEXT NOT NULL DEFAULT '',
    UNIQUE (person_id, platform, account_ref)
);
"""

_CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_personal_identities_owner
    ON personal_identities (owner_user_id);
CREATE INDEX IF NOT EXISTS idx_channel_bindings_owner_platform
    ON channel_bindings (owner_user_id, platform);
CREATE INDEX IF NOT EXISTS idx_channel_bindings_person
    ON channel_bindings (person_id);
"""


async def ensure_tables() -> None:
    if not is_pool_ready():
        return
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(_CREATE_IDENTITIES_SQL)
        await conn.execute(_CREATE_CHANNELS_SQL)
        await conn.execute(_CREATE_INDEX_SQL)


def _identity_from_dict(row: Mapping[str, Any]) -> PersonalIdentityRow:
    return PersonalIdentityRow(
        person_id=str(row["person_id"]),
        owner_user_id=str(row["owner_user_id"]),
        display_name=str(row.get("display_name") or ""),
        bio=str(row.get("bio") or ""),
        primary_language=str(row.get("primary_language") or "zh-CN"),
        created_at=str(row.get("created_at") or ""),
        updated_at=str(row.get("updated_at") or ""),
    )


def _channel_from_dict(row: Mapping[str, Any]) -> ChannelBindingRow:
    raw_scopes = row.get("scopes_json")
    scopes_list: list[Any] = json.loads(raw_scopes) if isinstance(raw_scopes, str) else []
    raw_cfg = row.get("config_json")
    cfg_dict: dict[str, Any] = json.loads(raw_cfg) if isinstance(raw_cfg, str) else {}
    return ChannelBindingRow(
        channel_id=str(row["channel_id"]),
        person_id=str(row["person_id"]),
        owner_user_id=str(row["owner_user_id"]),
        platform=str(row["platform"]),
        account_ref=str(row["account_ref"]),
        display_name=str(row.get("display_name") or ""),
        scopes=tuple(str(s) for s in scopes_list),
        config=dict(cfg_dict) if isinstance(cfg_dict, Mapping) else {},
        is_active=bool(row.get("is_active", True)),
        created_at=str(row.get("created_at") or ""),
        updated_at=str(row.get("updated_at") or ""),
    )


async def ensure_personal_identity_for_owner(
    owner_user_id: str,
    display_name: str = "",
) -> PersonalIdentityRow:
    """Get or idempotently create the single root PersonalIdentity for an owner."""
    owner = (owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id cannot be empty")
    now = _now_iso()
    candidate_id = f"person_{uuid.uuid4().hex[:16]}"
    label = (display_name or "").strip() or owner

    if not is_pool_ready():
        async with _mem_lock:
            existing_id = _mem_owner_index.get(owner)
            if existing_id and existing_id in _mem_identities:
                return _mem_identities[existing_id]
            row = PersonalIdentityRow(
                person_id=candidate_id,
                owner_user_id=owner,
                display_name=label,
                created_at=now,
                updated_at=now,
            )
            _mem_identities[candidate_id] = row
            _mem_owner_index[owner] = candidate_id
            return row

    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        await conn.execute(
            """
            INSERT INTO personal_identities (
                person_id, owner_user_id, display_name, bio,
                primary_language, created_at, updated_at
            )
            VALUES (%s, %s, %s, '', 'zh-CN', %s, %s)
            ON CONFLICT (owner_user_id) DO NOTHING
            """,
            (candidate_id, owner, label, now, now),
        )
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT * FROM personal_identities WHERE owner_user_id = %s",
                (owner,),
            )
            fetched = await cur.fetchone()
    if fetched is None:
        raise RuntimeError(f"failed to ensure personal identity for owner {owner!r}")
    return _identity_from_dict(fetched)


async def get_personal_identity(person_id: str) -> PersonalIdentityRow | None:
    pid = (person_id or "").strip()
    if not pid:
        return None
    if not is_pool_ready():
        return _mem_identities.get(pid)
    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute("SELECT * FROM personal_identities WHERE person_id = %s", (pid,))
            row = await cur.fetchone()
    return _identity_from_dict(row) if row else None


async def get_personal_identity_by_owner(owner_user_id: str) -> PersonalIdentityRow | None:
    owner = (owner_user_id or "").strip()
    if not owner:
        return None
    if not is_pool_ready():
        pid = _mem_owner_index.get(owner)
        return _mem_identities.get(pid) if pid else None
    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT * FROM personal_identities WHERE owner_user_id = %s",
                (owner,),
            )
            row = await cur.fetchone()
    return _identity_from_dict(row) if row else None


async def list_personal_identities(limit: int = 500) -> list[PersonalIdentityRow]:
    """Return personal identities in creation order (bounded) for runtime jobs."""
    bounded = max(1, min(2000, int(limit)))
    if not is_pool_ready():
        rows = sorted(
            _mem_identities.values(),
            key=lambda item: (item.created_at, item.person_id),
        )
        return rows[:bounded]
    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT * FROM personal_identities ORDER BY created_at ASC, person_id ASC LIMIT %s",
                (bounded,),
            )
            rows = await cur.fetchall()
    return [_identity_from_dict(row) for row in rows]


async def update_personal_identity(
    person_id: str,
    *,
    owner_user_id: str,
    display_name: str | None = None,
    bio: str | None = None,
    primary_language: str | None = None,
) -> PersonalIdentityRow | None:
    pid = (person_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not pid or not owner:
        return None
    now = _now_iso()

    if not is_pool_ready():
        async with _mem_lock:
            existing = _mem_identities.get(pid)
            if existing is None or existing.owner_user_id != owner:
                return None
            updated = PersonalIdentityRow(
                person_id=existing.person_id,
                owner_user_id=existing.owner_user_id,
                display_name=(
                    display_name.strip() if display_name is not None else existing.display_name
                ),
                bio=bio.strip() if bio is not None else existing.bio,
                primary_language=(
                    primary_language.strip()
                    if primary_language is not None
                    else existing.primary_language
                ),
                created_at=existing.created_at,
                updated_at=now,
            )
            _mem_identities[pid] = updated
            return updated

    fields: dict[str, Any] = {"updated_at": now}
    if display_name is not None:
        fields["display_name"] = display_name.strip()
    if bio is not None:
        fields["bio"] = bio.strip()
    if primary_language is not None:
        fields["primary_language"] = primary_language.strip()
    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = [*fields.values(), pid, owner]

    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"UPDATE personal_identities SET {set_clause} "
                "WHERE person_id = %s AND owner_user_id = %s RETURNING *",
                values,
            )
            row = await cur.fetchone()
    return _identity_from_dict(row) if row else None


async def bind_channel(
    person_id: str,
    owner_user_id: str,
    *,
    platform: str,
    account_ref: str,
    display_name: str,
    scopes: Sequence[str] = (),
    config: Mapping[str, Any] | None = None,
) -> ChannelBindingRow:
    """Idempotently attach a platform/account binding to ``person_id``."""
    pid = (person_id or "").strip()
    owner = (owner_user_id or "").strip()
    plat = (platform or "").strip().lower()
    ref = (account_ref or "").strip()
    label = (display_name or "").strip() or ref
    if not pid or not owner or not plat or not ref:
        raise ValueError("person_id, owner_user_id, platform, and account_ref are required")
    identity = await get_personal_identity(pid)
    if identity is None or identity.owner_user_id != owner:
        raise PermissionError(f"personal identity {pid!r} not owned by caller")

    now = _now_iso()
    norm_scopes = tuple(dict.fromkeys(str(s).strip() for s in scopes if str(s).strip()))
    norm_config = dict(config or {})
    candidate_channel_id = f"ch_{uuid.uuid4().hex[:16]}"

    if not is_pool_ready():
        async with _mem_lock:
            for existing in _mem_channels.values():
                if (
                    existing.person_id == pid
                    and existing.platform == plat
                    and existing.account_ref == ref
                ):
                    return existing
            row = ChannelBindingRow(
                channel_id=candidate_channel_id,
                person_id=pid,
                owner_user_id=owner,
                platform=plat,
                account_ref=ref,
                display_name=label,
                scopes=norm_scopes,
                config=norm_config,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            _mem_channels[candidate_channel_id] = row
            return row

    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        await conn.execute(
            """
            INSERT INTO channel_bindings (
                channel_id, person_id, owner_user_id, platform, account_ref,
                display_name, scopes_json, config_json, is_active, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE, %s, %s)
            ON CONFLICT (person_id, platform, account_ref) DO NOTHING
            """,
            (
                candidate_channel_id,
                pid,
                owner,
                plat,
                ref,
                label,
                json.dumps(list(norm_scopes), ensure_ascii=False),
                json.dumps(norm_config, ensure_ascii=False),
                now,
                now,
            ),
        )
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT * FROM channel_bindings
                WHERE person_id = %s AND platform = %s AND account_ref = %s
                """,
                (pid, plat, ref),
            )
            fetched = await cur.fetchone()
    if fetched is None:
        raise RuntimeError(f"failed to bind channel {plat}:{ref} for {pid}")
    return _channel_from_dict(fetched)


async def list_channel_bindings(
    person_id: str,
    *,
    owner_user_id: str,
    platform: str | None = None,
) -> list[ChannelBindingRow]:
    pid = (person_id or "").strip()
    owner = (owner_user_id or "").strip()
    plat = (platform or "").strip().lower() or None
    if not pid or not owner:
        return []

    if not is_pool_ready():
        rows = [
            row
            for row in _mem_channels.values()
            if row.person_id == pid
            and row.owner_user_id == owner
            and (plat is None or row.platform == plat)
        ]
        return sorted(rows, key=lambda r: (r.platform, r.created_at, r.channel_id))

    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        async with conn.cursor(row_factory=dict_row) as cur:
            if plat is None:
                await cur.execute(
                    """
                    SELECT * FROM channel_bindings
                    WHERE person_id = %s AND owner_user_id = %s
                    ORDER BY platform ASC, created_at ASC, channel_id ASC
                    """,
                    (pid, owner),
                )
            else:
                await cur.execute(
                    """
                    SELECT * FROM channel_bindings
                    WHERE person_id = %s AND owner_user_id = %s AND platform = %s
                    ORDER BY created_at ASC, channel_id ASC
                    """,
                    (pid, owner, plat),
                )
            fetched = await cur.fetchall()
    return [_channel_from_dict(r) for r in fetched]


async def get_channel_binding(
    channel_id: str,
    *,
    owner_user_id: str | None = None,
) -> ChannelBindingRow | None:
    cid = (channel_id or "").strip()
    if not cid:
        return None
    owner = (owner_user_id or "").strip() or None

    if not is_pool_ready():
        row = _mem_channels.get(cid)
        if row is None:
            return None
        if owner is not None and row.owner_user_id != owner:
            return None
        return row

    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        async with conn.cursor(row_factory=dict_row) as cur:
            if owner is None:
                await cur.execute("SELECT * FROM channel_bindings WHERE channel_id = %s", (cid,))
            else:
                await cur.execute(
                    "SELECT * FROM channel_bindings WHERE channel_id = %s AND owner_user_id = %s",
                    (cid, owner),
                )
            fetched = await cur.fetchone()
    return _channel_from_dict(fetched) if fetched else None


async def update_channel_binding(
    channel_id: str,
    *,
    owner_user_id: str,
    display_name: str | None = None,
    scopes: Sequence[str] | None = None,
    config: Mapping[str, Any] | None = None,
    is_active: bool | None = None,
) -> ChannelBindingRow | None:
    cid = (channel_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not cid or not owner:
        return None
    now = _now_iso()

    if not is_pool_ready():
        async with _mem_lock:
            existing = _mem_channels.get(cid)
            if existing is None or existing.owner_user_id != owner:
                return None
            updated = ChannelBindingRow(
                channel_id=existing.channel_id,
                person_id=existing.person_id,
                owner_user_id=existing.owner_user_id,
                platform=existing.platform,
                account_ref=existing.account_ref,
                display_name=(
                    display_name.strip() if display_name is not None else existing.display_name
                ),
                scopes=(
                    tuple(dict.fromkeys(str(s).strip() for s in scopes if str(s).strip()))
                    if scopes is not None
                    else existing.scopes
                ),
                config=dict(config) if config is not None else dict(existing.config),
                is_active=is_active if is_active is not None else existing.is_active,
                created_at=existing.created_at,
                updated_at=now,
            )
            _mem_channels[cid] = updated
            return updated

    fields: dict[str, Any] = {"updated_at": now}
    if display_name is not None:
        fields["display_name"] = display_name.strip()
    if scopes is not None:
        clean_scopes = list(dict.fromkeys(str(s).strip() for s in scopes if str(s).strip()))
        fields["scopes_json"] = json.dumps(clean_scopes, ensure_ascii=False)
    if config is not None:
        fields["config_json"] = json.dumps(dict(config), ensure_ascii=False)
    if is_active is not None:
        fields["is_active"] = bool(is_active)
    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = [*fields.values(), cid, owner]

    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                f"UPDATE channel_bindings SET {set_clause} "
                "WHERE channel_id = %s AND owner_user_id = %s RETURNING *",
                values,
            )
            fetched = await cur.fetchone()
    return _channel_from_dict(fetched) if fetched else None


async def unbind_channel(channel_id: str, *, owner_user_id: str) -> bool:
    cid = (channel_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not cid or not owner:
        return False

    if not is_pool_ready():
        async with _mem_lock:
            existing = _mem_channels.get(cid)
            if existing is None or existing.owner_user_id != owner:
                return False
            del _mem_channels[cid]
            return True

    pool = get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            "DELETE FROM channel_bindings WHERE channel_id = %s AND owner_user_id = %s",
            (cid, owner),
        )
    return cur.rowcount == 1


async def sync_xhs_account_bindings(
    owner_user_id: str,
    accounts: Sequence[Any],
) -> list[ChannelBindingRow]:
    """Idempotently map legacy XHS ``AccountRow`` records into ``platform='xhs'`` bindings."""
    identity = await ensure_personal_identity_for_owner(owner_user_id)
    results: list[ChannelBindingRow] = []
    for account in accounts:
        account_id = str(getattr(account, "id", "") or "").strip()
        if not account_id:
            continue
        owner = str(getattr(account, "owner_user_id", "") or "").strip()
        if owner and owner != owner_user_id:
            continue
        name = str(getattr(account, "name", "") or account_id)
        niche = str(getattr(account, "niche", "") or "")
        binding = await bind_channel(
            identity.person_id,
            owner_user_id,
            platform="xhs",
            account_ref=account_id,
            display_name=name,
            scopes=("channel:read", "channel:write", "xhs:read", "xhs:write"),
            config={"niche": niche, "legacy_account_id": account_id},
        )
        results.append(binding)
    return results


async def delete_person_identity(person_id: str, *, owner_user_id: str) -> int:
    """Delete a person's bindings and identity row (memory or Postgres)."""
    pid = (person_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not pid or not owner:
        return 0
    if not is_pool_ready():
        removed = 0
        async with _mem_lock:
            for cid in [
                k
                for k, v in _mem_channels.items()
                if v.person_id == pid and v.owner_user_id == owner
            ]:
                del _mem_channels[cid]
                removed += 1
            ident = _mem_identities.get(pid)
            if ident is not None and ident.owner_user_id == owner:
                del _mem_identities[pid]
                _mem_owner_index.pop(owner, None)
                removed += 1
        return removed
    pool = get_pool()
    async with pool.connection() as conn:
        c1 = await conn.execute(
            "DELETE FROM channel_bindings WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
        c2 = await conn.execute(
            "DELETE FROM personal_identities WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
    return int((c1.rowcount or 0) + (c2.rowcount or 0))
