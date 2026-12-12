"""Recursive compound-cue recall for memory (ledger #93).

ReMind (arXiv:2610.16137) observes that a single fixed top-K pass misses
memories that only become relevant *after* another memory is recalled: the
query "川西自驾" does not lexically match "高反氧气瓶", yet the second is exactly
what the first should pull in.  This module adds one bounded second hop:

* ask the store once with the original query;
* if the page is not full, build a compound cue from the returned items' own
  tokens and ask once more;
* merge the two pages by stable key, keeping the original page first.

One extra hop only — no recursion, no model call, no new index.  Opt-in
``XHS_REMIND``: unset means recall keeps its exact single-pass behaviour.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from collections.abc import Sequence
from typing import Any

from backend.services.memory_scan import item_text, query_tokens

__all__ = [
    "MAX_EXTRA_TERMS",
    "REMIND_ENV",
    "expand_query",
    "merge_unique",
    "remind_enabled",
]

REMIND_ENV = "XHS_REMIND"

#: How many new compound-cue terms one second hop may add.
MAX_EXTRA_TERMS = 6

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def remind_enabled() -> bool:
    """Is the compound-cue second hop switched on?"""
    return os.environ.get(REMIND_ENV, "").strip().lower() in _TRUTHY


def _value_of(item: Any) -> Any:
    value = getattr(item, "value", None)
    return value if value is not None else item


def _item_text(item: Any) -> str:
    return item_text(_value_of(item))


def expand_query(
    query: str,
    items: Sequence[Any],
    *,
    max_extra_terms: int = MAX_EXTRA_TERMS,
) -> str:
    """Append the most frequent novel tokens from the first page to ``query``."""
    if not items or max_extra_terms <= 0:
        return query
    already = set(query_tokens(query))
    counts: Counter[str] = Counter()
    for item in items[:3]:
        for token in query_tokens(_item_text(item)):
            if token not in already and len(token) > 1:
                counts[token] += 1
    if not counts:
        return query
    terms = [token for token, _ in counts.most_common(max_extra_terms)]
    return f"{query} {' '.join(terms)}".strip()


def _key_of(item: Any) -> str:
    key = getattr(item, "key", None)
    if isinstance(key, str) and key:
        return f"key:{key}"
    value = _value_of(item)
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return repr(value)


def merge_unique(
    first: Sequence[Any],
    second: Sequence[Any],
    *,
    limit: int,
) -> list[Any]:
    """Keep the first page's order, append unseen second-page items up to ``limit``."""
    merged: list[Any] = []
    seen: set[str] = set()
    for item in (*first, *second):
        key = _key_of(item)
        if key in seen:
            continue
        seen.add(key)
        merged.append(item)
        if len(merged) >= max(0, limit):
            break
    return merged
