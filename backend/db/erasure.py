"""Cross-table purge helpers for the MemCut erasure path (ledger #53).

Deleting a workflow (one replayable turn) or a customer account currently leaves
several durable families behind: event telemetry, evaluator samples, quality
runs, execution leases and engagement effects are keyed by ``thread_id``, while
creator/creative memory and creator statistics are keyed by ``account_id``.
The LangGraph store side (memory rows and artifacts) lives in
:mod:`backend.services.memory_erasure`; this module owns the app tables.

Unlike the telemetry writers, these helpers are **not** best-effort: an erasure
is only complete when the rows are gone, so a storage failure propagates and
the API keeps the account/workflow row so the request stays retryable.

Two backends follow the project convention (``database-guidelines.md``):
PostgreSQL in production and a process-memory no-op when the pool is not ready
(tests/dev have no durable rows to purge).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from backend.db.pool import get_pool, is_pool_ready

logger = logging.getLogger("xhs_growth.db.erasure")

__all__ = [
    "ACCOUNT_TABLES",
    "CHANNEL_SCOPED_TABLES",
    "PERSONAL_TABLES",
    "THREAD_TABLES",
    "list_thread_ids_for_account",
    "purge_account_rows",
    "purge_channel_rows",
    "purge_person_rows",
    "purge_thread_rows",
]

#: Tables holding customer content/derived memory keyed by ``account_id``.
ACCOUNT_TABLES: tuple[str, ...] = (
    "creator_agent_models",
    "creator_agent_decisions",
    "creator_agent_relationships",
    "creator_agent_learning_signals",
    "creator_agent_actions",
    "creator_agent_action_executions",
    "creator_agent_model_revisions",
    "creator_account_stats",
    "creator_note_stats",
    "creative_style_dna",
    "creative_playbook",
    "creative_material_vault",
    "engagement_effects",
    "evaluator_config",
    "evaluator_samples",
    "quality_evaluation_runs",
)

#: Tables holding per-run rows keyed by ``thread_id``.
THREAD_TABLES: tuple[str, ...] = (
    "workflow_events",
    "quality_evaluation_runs",
    "evaluator_samples",
    "execution_leases",
    "engagement_effects",
)

#: Tables scoped by ``(person_id, channel_id)`` for single-channel erasure (M3-3).
CHANNEL_SCOPED_TABLES: tuple[str, ...] = (
    "channel_distribution_runs",
    "channel_bindings",
)

#: Tables holding Personal Growth Engine rows keyed by ``person_id`` (identity deleted last).
PERSONAL_TABLES: tuple[str, ...] = (
    "channel_distribution_runs",
    "canonical_assets",
    "capture_items",
    "scheduled_jobs",
    "quota_policies",
    "growth_scorecard_snapshots",
    "periodic_growth_reviews",
    "channel_bindings",
    "personal_identities",
)


async def _existing_tables(conn: Any, names: Sequence[str]) -> set[str]:
    """Return the subset of ``names`` that exists, without aborting a txn."""
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT relname FROM pg_class
            WHERE relkind = 'r' AND relname = ANY(%s)
            """,
            (list(names),),
        )
        rows = await cur.fetchall()
    return {str(row[0]) for row in rows}


async def _delete_count(conn: Any, sql: str, params: Sequence[Any]) -> int:
    async with conn.cursor() as cur:
        await cur.execute(sql, list(params))
        return int(cur.rowcount or 0)


async def _account_thread_ids(conn: Any, account_id: str) -> list[str]:
    """Every thread attributable to ``account_id``, including older orphans.

    ``workflows`` is the primary manifest. A thread whose workflow row was
    deleted before the erasure contract still has telemetry/lease rows; those
    tables have no account column, so their thread ids are scanned and matched
    against the exact ``xhs_{account_id}_`` minting prefix in Python (never a
    SQL LIKE pattern — account ids may contain wildcard characters).
    """
    found: set[str] = set()
    async with conn.cursor() as cur:
        await cur.execute(
            "SELECT thread_id FROM workflows WHERE account_id = %s",
            (account_id,),
        )
        found.update(str(row[0]) for row in await cur.fetchall() if row and row[0])

    prefix = f"xhs_{account_id}_"
    existing = await _existing_tables(conn, ("workflow_events", "execution_leases"))
    for table in ("workflow_events", "execution_leases"):
        if table not in existing:
            continue
        async with conn.cursor() as cur:
            await cur.execute(f"SELECT DISTINCT thread_id FROM {table}")
            found.update(
                thread_id
                for row in await cur.fetchall()
                if row and (thread_id := str(row[0])) and thread_id.startswith(prefix)
            )
    return sorted(found)


async def list_thread_ids_for_account(account_id: str) -> list[str]:
    """Return every workflow thread attributable to ``account_id``.

    The caller uses this to purge artifacts and checkpoints before the workflow
    rows disappear. Pool-not-ready means there are no durable workflow rows.
    """
    if not account_id or not is_pool_ready():
        return []
    pool = get_pool()
    async with pool.connection() as conn:
        return await _account_thread_ids(conn, account_id)


async def purge_thread_rows(thread_ids: Sequence[str]) -> dict[str, int]:
    """Delete per-run rows for ``thread_ids``; returns ``{table: deleted}``."""
    ids = [thread_id for thread_id in thread_ids if thread_id]
    if not ids or not is_pool_ready():
        return {}
    pool = get_pool()
    deleted: dict[str, int] = {}
    async with pool.connection() as conn:
        existing = await _existing_tables(conn, THREAD_TABLES)
        for table in THREAD_TABLES:
            if table not in existing:
                continue
            deleted[table] = await _delete_count(
                conn, f"DELETE FROM {table} WHERE thread_id = ANY(%s)", (ids,)
            )
    return deleted


async def purge_account_rows(account_id: str) -> dict[str, int]:
    """Delete one account's app-table rows; returns ``{table: deleted}``.

    Thread-scoped families are removed through the account's workflow ids in the
    same transaction, so the workflow rows can be deleted last without orphaning
    telemetry. Mutating ``accounts`` itself stays with the route's existing
    ``delete_account`` so the ownership check and row deletion remain one place.
    """
    if not account_id or not is_pool_ready():
        return {}
    pool = get_pool()
    deleted: dict[str, int] = {}
    async with pool.connection() as conn:
        thread_ids = await _account_thread_ids(conn, account_id)

        thread_existing = await _existing_tables(conn, THREAD_TABLES)
        if thread_ids:
            for table in THREAD_TABLES:
                if table not in thread_existing:
                    continue
                removed = await _delete_count(
                    conn, f"DELETE FROM {table} WHERE thread_id = ANY(%s)", (thread_ids,)
                )
                if removed:
                    deleted[table] = deleted.get(table, 0) + removed

        account_existing = await _existing_tables(conn, ACCOUNT_TABLES)
        for table in ACCOUNT_TABLES:
            if table not in account_existing:
                continue
            removed = await _delete_count(
                conn, f"DELETE FROM {table} WHERE account_id = %s", (account_id,)
            )
            if removed:
                deleted[table] = deleted.get(table, 0) + removed

        deleted["workflows"] = await _delete_count(
            conn, "DELETE FROM workflows WHERE account_id = %s", (account_id,)
        )
    return deleted


async def purge_channel_rows(person_id: str, channel_id: str) -> dict[str, int]:
    """Delete channel-scoped Personal Growth rows for ``(person_id, channel_id)``."""
    pid = (person_id or "").strip()
    cid = (channel_id or "").strip()
    if not pid or not cid or not is_pool_ready():
        return {}
    pool = get_pool()
    deleted: dict[str, int] = {}
    async with pool.connection() as conn:
        existing = await _existing_tables(conn, CHANNEL_SCOPED_TABLES)
        for table in CHANNEL_SCOPED_TABLES:
            if table not in existing:
                continue
            removed = await _delete_count(
                conn,
                f"DELETE FROM {table} WHERE person_id = %s AND channel_id = %s",
                (pid, cid),
            )
            if removed:
                deleted[table] = removed
    return deleted


async def purge_person_rows(person_id: str) -> dict[str, int]:
    """Delete all Personal Growth Engine rows for ``person_id`` (identity deleted last)."""
    pid = (person_id or "").strip()
    if not pid or not is_pool_ready():
        return {}
    pool = get_pool()
    deleted: dict[str, int] = {}
    async with pool.connection() as conn:
        existing = await _existing_tables(conn, PERSONAL_TABLES)
        for table in PERSONAL_TABLES:
            if table not in existing:
                continue
            removed = await _delete_count(
                conn, f"DELETE FROM {table} WHERE person_id = %s", (pid,)
            )
            if removed:
                deleted[table] = removed
    return deleted
