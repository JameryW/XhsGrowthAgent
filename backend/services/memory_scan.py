"""Small-account memory retrieval: scan before index (ledger #110).

RedMem-Store (arXiv:2611.35522) reports the production lesson from Xiaohongshu's
400M-user memory engine: for a *per-account* memory set under a few thousand
rows, a straight scan plus per-account lexical matching beats an ANN index —
there is no HNSW graph to lose recall on a filtered query, and no extra service
to operate.  This module is the deterministic, opt-in kernel of that rule:

* a scan is only considered when the account namespace fits ``MAX_SCAN_ITEMS``;
* a query with no lexical overlap falls back to semantic search (the scan is a
  precision layer, not a replacement for embeddings);
* CJK text is scored with character bigrams, so no tokenizer dependency.

Opt-in ``XHS_MEMORY_SCAN``: unset means the memory store keeps its exact
vector-search behaviour.  Nothing here writes, deletes, or re-embeds.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from collections.abc import Mapping
from typing import Any

__all__ = [
    "MAX_SCAN_ITEMS",
    "MEMORY_SCAN_ENV",
    "item_text",
    "memory_scan_enabled",
    "query_tokens",
    "rank_scan_items",
]

MEMORY_SCAN_ENV = "XHS_MEMORY_SCAN"

#: At or below this many rows a namespace is "small": scan it instead of asking
#: the vector index.  Above it, the index earns its keep and the old path wins.
MAX_SCAN_ITEMS = 5000

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_WORD_RE = re.compile(r"[A-Za-z0-9_]+")


def memory_scan_enabled() -> bool:
    """Is the scan-before-index path switched on?"""
    return os.environ.get(MEMORY_SCAN_ENV, "").strip().lower() in _TRUTHY


def query_tokens(text: str) -> list[str]:
    """Lexical tokens: ASCII words plus CJK character bigrams.

    A one-character CJK run stays a unigram (there is no bigram to take), which
    keeps short queries such as ``茶`` searchable.
    """
    lowered = (text or "").lower()
    tokens = _WORD_RE.findall(lowered)
    for run in _CJK_RUN_RE.findall(lowered):
        if len(run) <= 2:
            tokens.append(run)
        else:
            tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return tokens


def item_text(value: Any) -> str:
    """Flatten the string-ish leaves of one stored value for lexical scoring."""
    if isinstance(value, Mapping):
        return " ".join(item_text(item) for item in value.values())
    if isinstance(value, (list, tuple, set)):
        return " ".join(item_text(item) for item in value)
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    return ""


def rank_scan_items(query: str, items: list[Any], limit: int) -> list[Any] | None:
    """Rank scanned items by lexical overlap with ``query``.

    Returns:
        ``None`` when no item shares a token with the query — the caller should
        fall back to semantic search.  ``[]`` when the namespace is genuinely
        empty (there is nothing to fall back to).  Otherwise the top ``limit``
        items, ties broken by their scan order.
    """
    if not items:
        return []
    wanted = set(query_tokens(query))
    if not wanted:
        return None
    scored: list[tuple[int, int, Any]] = []
    for index, item in enumerate(items):
        value = getattr(item, "value", None)
        counts = Counter(query_tokens(item_text(value)))
        score = sum(counts[token] for token in wanted)
        if score:
            scored.append((score, index, item))
    if not scored:
        return None
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [item for _, _, item in scored[: max(0, limit)]]
