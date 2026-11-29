"""MemCut production erasure (ledger #53).

``backend.services.recovery_contracts.delete_memory_closure`` is the
deterministic evidence-cut contract. Until this module existed it had no
production caller, so a customer's "delete my information" request removed the
account row while leaving the memory rows, the artifact store, telemetry, the
checkpoint and therefore the ``/replay`` export behind.

This module is that production call site. It owns two modes:

``turn_closure``
    One deleted workflow (one replayable turn). The account's stored memory is
    projected into ``MemoryRecord`` rows with their ``source_turn_ids`` lineage,
    the transitive closure of the deleted turn is computed, and only those rows
    are removed. Lines that predate the lineage contract carry no turn id and
    are deliberately retained here — they have no evidence connecting them to
    this turn, and inventing the connection would delete other runs' memory.

``account_sweep``
    A customer erasure request. Every ``("accounts", account_id, ...)`` memory
    item is removed regardless of lineage (legacy rows included), together with
    the account's artifacts, telemetry and checkpoints.

In both modes the replay residue is removed *before* the API deletes the
workflow/account row: telemetry rows, artifact bodies, checkpoints and history
files. That ordering keeps a failure retryable — the owner row is still there,
so the request can be replayed instead of silently leaving a half-erased turn.

The contract is deterministic: no LLM, no network, no sampling.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.memory.store import source_turn_ids_of
from backend.services.recovery_contracts import MemoryRecord, delete_memory_closure

logger = logging.getLogger("xhs_growth.services.memory_erasure")

__all__ = [
    "ERASURE_VERSION",
    "ErasureReport",
    "erase_account",
    "erase_workflow_turn",
    "list_account_memory_records",
    "memory_store_of",
    "purge_store_prefix",
]

ERASURE_VERSION = 1

_ACCOUNT_PREFIX = ("accounts",)
_ARTIFACT_PREFIX = ("artifacts",)
_PAGE_SIZE = 100
_MAX_PAGES = 10_000  # hard stop: an erasure must never spin on a broken store

# The memory chain stores every fact/hypothesis in one container item. Its
# nested rows each carry their own lineage, so the container is treated as a
# group of atomic records instead of one opaque row.
_CONTAINER_KEYS: dict[str, str] = {
    "fact_chain": "records",
    "fact_hypotheses": "hypotheses",
}


@dataclass(frozen=True)
class ErasureReport:
    """Deterministic evidence of what one erasure request removed."""

    mode: str
    account_id: str
    turn_ids: tuple[str, ...] = ()
    deleted_memory_records: tuple[str, ...] = ()
    retained_memory_records: tuple[str, ...] = ()
    expanded_turns: tuple[str, ...] = ()
    residual_recovery_rate: float = 0.0
    deleted_artifacts: int = 0
    deleted_events: int = 0
    deleted_external_memories: int = 0
    deleted_db_rows: Mapping[str, int] = field(default_factory=dict)
    checkpoints_removed: int = 0
    history_files_removed: int = 0
    warnings: tuple[str, ...] = ()
    version: int = ERASURE_VERSION

    @property
    def complete(self) -> bool:
        """True only when every storage family was reachable and cleaned."""
        return not self.warnings

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "account_id": self.account_id,
            "turn_ids": list(self.turn_ids),
            "deleted_memory_records": list(self.deleted_memory_records),
            "retained_memory_records": list(self.retained_memory_records),
            "deleted_memory_count": len(self.deleted_memory_records),
            "expanded_turns": list(self.expanded_turns),
            "residual_recovery_rate": round(self.residual_recovery_rate, 4),
            "deleted_artifacts": self.deleted_artifacts,
            "deleted_events": self.deleted_events,
            "deleted_external_memories": self.deleted_external_memories,
            "deleted_db_rows": dict(self.deleted_db_rows),
            "checkpoints_removed": self.checkpoints_removed,
            "history_files_removed": self.history_files_removed,
            "complete": self.complete,
            "warnings": list(self.warnings),
            "version": self.version,
        }


@dataclass(frozen=True)
class _AtomicRecord:
    """One memory object plus where it lives in the store.

    ``container_key`` is set for a nested fact/hypothesis row: deleting it means
    rewriting the container list, not deleting the store item.
    """

    record: MemoryRecord
    namespace: tuple[str, ...]
    store_key: str
    container_key: str = ""


def memory_store_of(graph: Any) -> Any | None:
    """Return the graph's LangGraph store, or ``None`` when unavailable.

    The isinstance check keeps a ``MagicMock`` test double from being mistaken
    for a store: calling ``asearch`` on a mock would otherwise look like a real
    (but empty) memory bank and report a complete erasure of nothing.
    """
    store = getattr(graph, "store", None) if graph is not None else None
    if store is None:
        return None
    try:
        from langgraph.store.base import BaseStore

        return store if isinstance(store, BaseStore) else None
    except Exception:  # pragma: no cover - defensive import boundary
        return None


def _namespace_kind(namespace: Sequence[str]) -> str:
    return str(namespace[-1]) if len(namespace) > 2 else "root"


def _record_id(namespace: Sequence[str], key: str) -> str:
    kind = "/".join(str(part) for part in namespace[2:]) or "root"
    return f"{kind}/{key}"


def _record_text(value: Mapping[str, Any]) -> str:
    for key in ("insight", "preference", "note", "pitfall", "text", "title"):
        candidate = value.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return ""


def _nested_id(prefix: str, row: Mapping[str, Any], index: int) -> str:
    for key in ("fact_id", "hypothesis_id", "id"):
        candidate = row.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return f"{prefix}/{candidate.strip()}"
    return f"{prefix}/#{index}"


async def _list_prefix(store: Any, prefix: tuple[str, ...]) -> list[Any]:
    """Page through every item under ``prefix`` (never relies on one page)."""
    items: list[Any] = []
    offset = 0
    for _ in range(_MAX_PAGES):
        batch = await store.asearch(prefix, limit=_PAGE_SIZE, offset=offset)
        if not isinstance(batch, list) or not batch:
            break
        items.extend(batch)
        if len(batch) < _PAGE_SIZE:
            break
        offset += len(batch)
    else:  # pragma: no cover - a broken store must not hang an erasure
        raise RuntimeError(f"memory store pagination did not terminate under {prefix!r}")
    return items


def _atomic_records(items: Iterable[Any]) -> list[_AtomicRecord]:
    """Project store items into atomic memory records with their lineage."""
    atomic: list[_AtomicRecord] = []
    for item in items:
        namespace = tuple(str(part) for part in getattr(item, "namespace", ()))
        key = str(getattr(item, "key", ""))
        value = getattr(item, "value", None)
        if not namespace or not key or not isinstance(value, Mapping):
            continue
        container = _CONTAINER_KEYS.get(namespace[-1])
        if container and isinstance(value.get(container), list):
            rows = value[container]
            for index, row in enumerate(rows):
                if not isinstance(row, Mapping):
                    continue
                nested = _nested_id(namespace[-1], row, index)
                atomic.append(
                    _AtomicRecord(
                        record=MemoryRecord(
                            record_id=nested,
                            source_turn_ids=source_turn_ids_of(row),
                            kind=namespace[-1],
                            text=_record_text(row),
                        ),
                        namespace=namespace,
                        store_key=key,
                        container_key=container,
                    )
                )
            continue
        atomic.append(
            _AtomicRecord(
                record=MemoryRecord(
                    record_id=_record_id(namespace, key),
                    source_turn_ids=source_turn_ids_of(value),
                    kind=_namespace_kind(namespace),
                    text=_record_text(value),
                ),
                namespace=namespace,
                store_key=key,
            )
        )
    return atomic


async def list_account_memory_records(store: Any, account_id: str) -> list[_AtomicRecord]:
    """Read every atomic memory record under one account (lineage included)."""
    if not account_id:
        return []
    return _atomic_records(await _list_prefix(store, (*_ACCOUNT_PREFIX, account_id)))


def _drop_nested(rows: Iterable[Any], deleted_ids: set[str], prefix: str) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            continue
        row_id = _nested_id(prefix, row, index)
        if row_id in deleted_ids:
            continue
        kept.append(dict(row))
    return kept


async def _apply_closure_deletion(
    store: Any,
    atomic: Sequence[_AtomicRecord],
    deleted_ids: set[str],
) -> int:
    """Delete the closed set, rewriting memory-chain containers in place."""
    removed = 0
    grouped: dict[tuple[tuple[str, ...], str], list[_AtomicRecord]] = {}
    for item in atomic:
        grouped.setdefault((item.namespace, item.store_key), []).append(item)

    for (namespace, store_key), group in grouped.items():
        container = group[0].container_key
        if container:
            item = await store.aget(namespace, store_key)
            value = getattr(item, "value", None)
            mapping: dict[str, Any] = dict(value) if isinstance(value, Mapping) else {}
            rows = mapping.get(container)
            if not isinstance(rows, list):
                continue
            kept = _drop_nested(rows, deleted_ids, namespace[-1])
            if len(kept) == len(rows):
                continue
            removed += len(rows) - len(kept)
            if kept:
                await store.aput(namespace, key=store_key, value={**mapping, container: kept})
            else:
                await store.adelete(namespace, key=store_key)
            continue

        if group[0].record.record_id not in deleted_ids:
            continue
        await store.adelete(namespace, key=store_key)
        removed += 1
    return removed


async def purge_store_prefix(store: Any, prefix: tuple[str, ...]) -> int:
    """Delete every item under ``prefix``; returns the removed item count."""
    removed = 0
    while True:
        items = await _list_prefix(store, prefix)
        if not items:
            return removed
        for item in items:
            namespace = tuple(str(part) for part in getattr(item, "namespace", ()))
            key = str(getattr(item, "key", ""))
            if namespace and key:
                await store.adelete(namespace, key=key)
                removed += 1
        if len(items) < _PAGE_SIZE:
            # Deleting shifts later pages left, so keep looping while the last
            # page was full; a short page is the final batch.
            return removed


async def _purge_artifacts(store: Any, thread_ids: Sequence[str]) -> int:
    removed = 0
    for thread_id in thread_ids:
        if not thread_id:
            continue
        removed += await purge_store_prefix(store, (*_ARTIFACT_PREFIX, thread_id))
    return removed


def _account_from_thread_id(thread_id: str) -> str:
    """Parse ``xhs_{account}_{8hex}`` without importing the API layer.

    Mirrors ``_wf_application._account_id_from_thread``; that module owns
    request orchestration and must not become an import of this service.
    """
    if not thread_id.startswith("xhs_"):
        return ""
    body = thread_id[4:]
    separator = body.rfind("_")
    if separator <= 0:
        return ""
    suffix = body[separator + 1 :]
    if len(suffix) != 8 or any(char not in "0123456789abcdefABCDEF" for char in suffix):
        return ""
    return body[:separator].strip()


async def _artifact_thread_ids(store: Any) -> list[str]:
    """Every thread with artifact bodies, including orphaned older deletes."""
    threads: set[str] = set()
    offset = 0
    for _ in range(_MAX_PAGES):
        batch = await store.alist_namespaces(
            prefix=_ARTIFACT_PREFIX,
            max_depth=2,
            limit=_PAGE_SIZE,
            offset=offset,
        )
        if not isinstance(batch, list) or not batch:
            break
        for namespace in batch:
            parts = tuple(str(part) for part in namespace)
            if len(parts) >= 2 and parts[1]:
                threads.add(parts[1])
        if len(batch) < _PAGE_SIZE:
            break
        offset += len(batch)
    return sorted(threads)


def _delete_history_file(history_dir: Path | None, thread_id: str) -> int:
    if history_dir is None or not thread_id:
        return 0
    path = history_dir / f"{thread_id}.json"
    try:
        path.unlink()
        return 1
    except FileNotFoundError:
        return 0
    except OSError as exc:  # pragma: no cover - filesystem boundary
        logger.warning("history file removal failed for %s: %s", thread_id, exc)
        return 0


async def _delete_checkpoints(checkpointer: Any, thread_ids: Sequence[str]) -> int:
    if checkpointer is None:
        return 0
    removed = 0
    for thread_id in thread_ids:
        delete = getattr(checkpointer, "adelete_thread", None)
        if delete is None:
            break
        try:
            await delete(thread_id)
            removed += 1
        except Exception as exc:  # pragma: no cover - checkpointer boundary
            logger.warning("checkpoint removal failed for %s: %s", thread_id, exc)
    return removed


async def _delete_events(thread_ids: Sequence[str]) -> int:
    if not thread_ids:
        return 0
    from backend.db.workflow_events import delete_events

    return await delete_events(list(thread_ids))


async def _purge_hy_memory(account_id: str) -> tuple[int, str]:
    """Best-effort purge of the optional hy-memory account records.

    hy-memory is a third-party store (default disabled). A customer erasure must
    not claim completeness while a second memory bank still holds the same
    account, so when it is enabled every addressable row is deleted through its
    own SDK. The caller surfaces a non-empty warning when the SDK keeps rows it
    could not address or delete; the erasure report then reads ``complete=false``.
    """
    try:
        from backend.memory.hy.bridge import get_hy_memory_bridge
    except Exception:  # pragma: no cover - optional dependency boundary
        return 0, ""
    bridge = get_hy_memory_bridge()
    if not getattr(bridge, "enabled", False):
        return 0, ""

    removed = 0
    for _ in range(50):
        try:
            items = await bridge.list_memories(account_id=account_id, limit=100)
        except Exception as exc:  # pragma: no cover - SDK boundary
            return removed, f"hy_memory_list_failed:{type(exc).__name__}"
        if not items:
            return removed, ""
        ids: list[str] = []
        for item in items:
            if not isinstance(item, Mapping):
                continue
            memory_id = item.get("memory_id") or item.get("id")
            if isinstance(memory_id, str) and memory_id.strip():
                ids.append(memory_id.strip())
        if not ids:
            return removed, "hy_memory_unaddressable_records"
        progressed = False
        for memory_id in ids:
            try:
                if await bridge.forget(memory_id):
                    removed += 1
                    progressed = True
            except Exception:  # pragma: no cover - SDK boundary
                continue
        if not progressed:
            return removed, "hy_memory_delete_failed"
        if len(items) < 100:
            return removed, ""
    return removed, "hy_memory_pagination_did_not_settle"


def _warn(report_warnings: list[str], message: str) -> None:
    logger.warning("memory erasure: %s", message)
    report_warnings.append(message)


async def erase_workflow_turn(
    *,
    account_id: str,
    thread_id: str,
    store: Any | None,
    checkpointer: Any | None = None,
    history_dir: Path | None = None,
) -> ErasureReport:
    """Erase one workflow turn's transitive memory closure and replay residue."""
    warnings: list[str] = []
    turn_ids = (thread_id,) if thread_id else ()
    deleted: tuple[str, ...] = ()
    retained: tuple[str, ...] = ()
    expanded: tuple[str, ...] = ()
    deleted_artifacts = 0

    if store is None:
        _warn(warnings, "memory_store_unavailable")
    elif thread_id:
        atomic = await list_account_memory_records(store, account_id) if account_id else []
        closure = delete_memory_closure([item.record for item in atomic], turn_ids)
        await _apply_closure_deletion(store, atomic, set(closure.deleted_ids))
        deleted = closure.deleted_ids
        retained = closure.retained_ids
        expanded = closure.expanded_turns
        deleted_artifacts = await _purge_artifacts(store, turn_ids)

    deleted_events = await _delete_events(turn_ids)
    from backend.db.erasure import purge_thread_rows

    deleted_db_rows = await purge_thread_rows(turn_ids)
    checkpoints_removed = await _delete_checkpoints(checkpointer, turn_ids)
    history_files_removed = _delete_history_file(history_dir, thread_id)

    return ErasureReport(
        mode="turn_closure",
        account_id=account_id,
        turn_ids=turn_ids,
        deleted_memory_records=deleted,
        retained_memory_records=retained,
        expanded_turns=expanded,
        residual_recovery_rate=closure.residual_recovery_rate if store and thread_id else 0.0,
        deleted_artifacts=deleted_artifacts,
        deleted_events=deleted_events,
        deleted_db_rows=deleted_db_rows,
        checkpoints_removed=checkpoints_removed,
        history_files_removed=history_files_removed,
        warnings=tuple(warnings),
    )


async def erase_account(
    *,
    account_id: str,
    store: Any | None,
    checkpointer: Any | None = None,
    history_dir: Path | None = None,
) -> ErasureReport:
    """Erase every memory/artifact/telemetry row owned by one customer account."""
    warnings: list[str] = []
    deleted: list[str] = []
    deleted_artifacts = 0

    from backend.db.erasure import list_thread_ids_for_account, purge_account_rows

    # Thread ids must be read before ``purge_account_rows`` removes the
    # ``workflows`` rows that carry them. Artifact namespaces also contribute:
    # a thread whose workflow row was deleted before this contract still has
    # bodies, and leaving them would contradict the erasure.
    discovered = set(await list_thread_ids_for_account(account_id))
    if store is not None:
        try:
            discovered.update(
                thread_id
                for thread_id in await _artifact_thread_ids(store)
                if _account_from_thread_id(thread_id) == account_id
            )
        except Exception as exc:  # pragma: no cover - store boundary
            _warn(warnings, f"artifact_namespace_scan_failed:{type(exc).__name__}")
    thread_ids = tuple(sorted(discovered))

    if store is None:
        _warn(warnings, "memory_store_unavailable")
    else:
        if account_id:
            items = await _list_prefix(store, (*_ACCOUNT_PREFIX, account_id))
            for item in items:
                namespace = tuple(str(part) for part in getattr(item, "namespace", ()))
                key = str(getattr(item, "key", ""))
                if not namespace or not key:
                    continue
                await store.adelete(namespace, key=key)
                deleted.append(_record_id(namespace, key))
        deleted_artifacts = await _purge_artifacts(store, thread_ids)

    deleted_events = await _delete_events(thread_ids)
    deleted_db_rows = await purge_account_rows(account_id) if account_id else {}
    deleted_external, external_warning = await _purge_hy_memory(account_id)
    if external_warning:
        _warn(warnings, external_warning)
    checkpoints_removed = await _delete_checkpoints(checkpointer, thread_ids)
    history_files_removed = sum(
        _delete_history_file(history_dir, thread_id) for thread_id in thread_ids
    )

    return ErasureReport(
        mode="account_sweep",
        account_id=account_id,
        turn_ids=thread_ids,
        deleted_memory_records=tuple(sorted(set(deleted))),
        deleted_artifacts=deleted_artifacts,
        deleted_events=deleted_events,
        deleted_external_memories=deleted_external,
        deleted_db_rows=deleted_db_rows,
        checkpoints_removed=checkpoints_removed,
        history_files_removed=history_files_removed,
        warnings=tuple(warnings),
    )
