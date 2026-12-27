"""Long-term memory manager — namespace-based memory with semantic + keyword search."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

from backend.services.memory_scan import MAX_SCAN_ITEMS, memory_scan_enabled, rank_scan_items

if TYPE_CHECKING:
    # BaseStore only appears in annotations. Importing langgraph.store.base at
    # module load pulls langchain_core.runnables (~0.4s) on every import of
    # backend.memory.store (pulled by agents.base → MemoryManager). Deferred.
    from langgraph.store.base import BaseStore

# Value key carrying the workflow-turn lineage of one derived memory row.
# MemCut (ledger #53) deletes a turn's transitive closure by this key, so every
# writer that can be traced to a run must stamp it. Rows written before this
# contract have no key and are only removed by a full account sweep.
SOURCE_TURNS_KEY = "source_turn_ids"


def normalize_source_turn_ids(values: Iterable[object] | object) -> tuple[str, ...]:
    """Return stable, de-duplicated turn ids from a loose caller value."""
    if isinstance(values, str):
        candidates: Iterable[object] = (values,)
    elif isinstance(values, Iterable):
        candidates = values
    else:
        return ()
    turns = {value.strip() for value in candidates if isinstance(value, str) and value.strip()}
    return tuple(sorted(turns))


def source_turn_ids_of(value: Mapping[str, Any] | None) -> tuple[str, ...]:
    """Read lineage from a stored row; missing/invalid lineage is empty."""
    if not isinstance(value, Mapping):
        return ()
    return normalize_source_turn_ids(value.get(SOURCE_TURNS_KEY))


def memory_record_key(kind: str, text: str) -> str:
    """Deterministic store key for insight / preference / strategy_note rows.

    Same ``kind`` + stripped ``text`` always yields the same key so repeated
    writes upsert instead of stacking uuid rows (票 5aj; mirrors
    ``candidate_id_for`` sha256 + short-hex style). Metadata is not part of the
    key — same text with different metadata overwrites the value.

    Raises:
        ValueError: empty or whitespace-only ``text`` (illegal input).
    """
    stripped = text.strip()
    if not stripped:
        raise ValueError("memory record text must be a non-empty string")
    digest = hashlib.sha256(f"{kind}\x1f{stripped}".encode()).hexdigest()
    return f"mem_{digest[:16]}"


def _keyword_filter(items: list[Any], keywords: list[str]) -> list[Any]:
    """Post-filter asearch results by keywords — all keywords must appear in any value field."""
    if not keywords:
        return items
    kw_lower = [k.lower() for k in keywords]
    filtered = []
    for item in items:
        # Concatenate all string values for keyword matching
        text = " ".join(
            str(v) for v in item.value.values() if isinstance(v, (str, int, float, bool))
        ).lower()
        if all(kw in text for kw in kw_lower):
            filtered.append(item)
    return filtered


class MemoryManager:
    """管理个人增长操作系统的长期记忆"""

    def __init__(self, account_id: str):
        self.account_id = account_id

    # ── Namespace helpers ──

    @property
    def account_ns(self) -> tuple[str, str]:
        return ("accounts", self.account_id)

    @property
    def content_history_ns(self) -> tuple[str, str, str]:
        return ("accounts", self.account_id, "content_history")

    @property
    def audience_ns(self) -> tuple[str, str, str]:
        return ("accounts", self.account_id, "audience_preferences")

    @property
    def insights_ns(self) -> tuple[str, str, str]:
        return ("accounts", self.account_id, "performance_insights")

    @property
    def strategy_ns(self) -> tuple[str, str, str]:
        return ("accounts", self.account_id, "strategy_notes")

    @property
    def negative_pitfalls_ns(self) -> tuple[str, str, str]:
        """Low-outcome lessons: what *not* to repeat (Outcome-Verified gate)."""
        return ("accounts", self.account_id, "negative_pitfalls")

    # ── Write ──

    async def _store_with_lineage(
        self,
        store: BaseStore,
        namespace: tuple[str, ...],
        key: str,
        value: dict[str, Any],
        source_turn_ids: Iterable[object] | object,
    ) -> None:
        """Write one row, merging MemCut turn lineage into the stored value.

        No lineage keeps the legacy exact write (same arguments, same value).
        With lineage the row keeps the union of every turn that ever produced
        it: an upsert of identical text from a second run must not erase the
        first run's provenance, otherwise deleting that run would silently
        retain derived memory. Reads are best-effort — a store that cannot
        serve ``aget`` still gets the new lineage written.
        """
        turns = normalize_source_turn_ids(source_turn_ids)
        if not turns:
            await store.aput(namespace, key=key, value=value)
            return
        existing: tuple[str, ...] = ()
        try:
            item = await store.aget(namespace, key)
        except Exception:  # pragma: no cover - defensive store boundary
            item = None
        if item is not None:
            existing = source_turn_ids_of(getattr(item, "value", None))
        merged = tuple(sorted(set(existing) | set(turns)))
        await store.aput(
            namespace,
            key=key,
            value={**value, SOURCE_TURNS_KEY: list(merged)},
        )

    async def store_content_record(
        self,
        store: BaseStore,
        post_id: str,
        record: dict[str, Any],
        *,
        source_turn_ids: Iterable[object] | object = (),
    ) -> None:
        await self._store_with_lineage(
            store, self.content_history_ns, post_id, record, source_turn_ids
        )

    async def store_insight(
        self,
        store: BaseStore,
        insight: str,
        metadata: dict[str, Any],
        *,
        source_turn_ids: Iterable[object] | object = (),
    ) -> None:
        await self._store_with_lineage(
            store,
            self.insights_ns,
            memory_record_key("insight", insight),
            {"insight": insight, **metadata},
            source_turn_ids,
        )

    async def store_audience_preference(
        self,
        store: BaseStore,
        preference: str,
        data: dict[str, Any],
        *,
        source_turn_ids: Iterable[object] | object = (),
    ) -> None:
        await self._store_with_lineage(
            store,
            self.audience_ns,
            memory_record_key("preference", preference),
            {"preference": preference, **data},
            source_turn_ids,
        )

    async def store_strategy_note(
        self,
        store: BaseStore,
        note: str,
        data: dict[str, Any],
        *,
        source_turn_ids: Iterable[object] | object = (),
    ) -> None:
        await self._store_with_lineage(
            store,
            self.strategy_ns,
            memory_record_key("strategy_note", note),
            {"note": note, **data},
            source_turn_ids,
        )

    async def store_negative_pitfall(
        self,
        store: BaseStore,
        pitfall: str,
        data: dict[str, Any],
        *,
        source_turn_ids: Iterable[object] | object = (),
    ) -> None:
        """Record a low-outcome lesson in the negative pitfalls pool."""
        await self._store_with_lineage(
            store,
            self.negative_pitfalls_ns,
            memory_record_key("negative_pitfall", pitfall),
            {"pitfall": pitfall, **data},
            source_turn_ids,
        )

    # ── Read (semantic search + keyword filter) ──
    #
    # 失败即抛（票 5m）：这四个方法原来各自 ``except Exception: return []``，
    # 而 ``[]`` 同时也是"读到了、确实没有"的答案 —— 调用方无法区分"没有记忆"
    # 与"记忆库挂了"。现在空列表只表示前一个事实；读失败原样上抛，由调用方
    # 决定降级（上层 ``context.retrieval`` 的 ``RetrievalResult`` 就是这样做的，
    # 它会给出 DEGRADED 而不是 EMPTY）。

    async def _scan_recall(
        self,
        store: BaseStore,
        namespace: tuple[str, ...],
        query: str,
        limit: int,
        *,
        keywords: list[str] | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]] | None:
        """Scan a small namespace and rank lexically; ``None`` means "use the index".

        ``[]`` is a real answer (the namespace is empty).  ``None`` is the
        fallback signal — too many rows, or no lexical overlap with the query,
        in which case semantic search is still the better reader.
        """
        if not memory_scan_enabled():
            return None
        scanned = await store.asearch(namespace, filter=filter, limit=MAX_SCAN_ITEMS + 1)
        if not scanned:
            return []
        if len(scanned) > MAX_SCAN_ITEMS:
            return None
        ranked = rank_scan_items(query, list(scanned), limit * 2 if keywords else limit)
        if ranked is None:
            return None
        if keywords:
            ranked = _keyword_filter(ranked, keywords)
        return [item.value for item in ranked[:limit]]

    async def _recall(
        self,
        store: BaseStore,
        namespace: tuple[str, ...],
        query: str,
        limit: int,
        *,
        keywords: list[str] | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        scanned = await self._scan_recall(
            store, namespace, query, limit, keywords=keywords, filter=filter
        )
        if scanned is not None:
            return scanned
        # Over-fetch to compensate for keyword filtering
        fetch_limit = limit * 2 if keywords else limit
        items = await store.asearch(
            namespace,
            query=query,
            limit=fetch_limit,
            filter=filter,
        )
        if keywords:
            items = _keyword_filter(items, keywords)
        return [item.value for item in items[:limit]]

    async def recall_similar_content(
        self,
        store: BaseStore,
        query: str,
        limit: int = 5,
        *,
        keywords: list[str] | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return await self._recall(
            store,
            self.content_history_ns,
            query,
            limit,
            keywords=keywords,
            filter=filter,
        )

    async def recall_audience_preferences(
        self,
        store: BaseStore,
        query: str,
        limit: int = 3,
        *,
        keywords: list[str] | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return await self._recall(
            store,
            self.audience_ns,
            query,
            limit,
            keywords=keywords,
            filter=filter,
        )

    async def recall_insights(
        self,
        store: BaseStore,
        query: str,
        limit: int = 5,
        *,
        keywords: list[str] | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return await self._recall(
            store,
            self.insights_ns,
            query,
            limit,
            keywords=keywords,
            filter=filter,
        )

    async def recall_strategy_notes(
        self,
        store: BaseStore,
        query: str,
        limit: int = 3,
        *,
        keywords: list[str] | None = None,
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return await self._recall(
            store,
            self.strategy_ns,
            query,
            limit,
            keywords=keywords,
            filter=filter,
        )
