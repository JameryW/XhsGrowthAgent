"""Scene-scoped visual reference memory (ledger #64, deterministic subset).

ScopeMem keeps visual choices local to a scene instead of letting one global
style dominate.  This module stores a bounded per-account library of compact
visual references (scene, topic, style, layout, palette, cover prompt) and
recalls the top matches for a new scene/topic with token overlap — no image
embeddings and no network.

Opt-in ``XHS_SCOPE_MEMORY``: unset means ``visual_designer`` neither reads nor
writes a reference library and its prompt/plan stay unchanged.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger("xhs_growth.services.visual_reference_memory")

__all__ = [
    "MAX_REFERENCES",
    "SCOPE_MEMORY_ENV",
    "format_visual_references",
    "recall_visual_references",
    "record_visual_reference",
    "scope_memory_enabled",
]

SCOPE_MEMORY_ENV = "XHS_SCOPE_MEMORY"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_NAMESPACE_SUFFIX = "visual_references"
_REFERENCES_KEY = "references"
MAX_REFERENCES = 20
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]+")


def scope_memory_enabled() -> bool:
    """Is the scene-scoped visual reference library switched on?"""
    return os.environ.get(SCOPE_MEMORY_ENV, "").strip().lower() in _TRUTHY


def _namespace(account_id: str) -> tuple[str, str, str]:
    return ("accounts", str(account_id or "default"), _NAMESPACE_SUFFIX)


def _features(text: object) -> set[str]:
    features: set[str] = set()
    for token in _TOKEN_RE.findall(str(text or "").lower()):
        if token.isascii() or len(token) == 1:
            features.add(token)
        else:
            features.update(token[index : index + 2] for index in range(len(token) - 1))
    return features


def _text(value: object) -> str:
    return str(value or "").strip()


def _strings(value: object, limit: int = 6) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [_text(item) for item in value if _text(item)][:limit]


def _entry_from_plan(
    plan: Mapping[str, Any],
    *,
    scene: str,
    topic: str,
    stamp: str,
) -> dict[str, Any]:
    style = _text(plan.get("style_name") or plan.get("visual_style") or plan.get("style"))
    layout = _text(
        plan.get("layout_type") or plan.get("layout_preference") or plan.get("layout_style")
    )
    cover = _text(plan.get("cover_prompt"))[:200]
    prompts = [_text(item)[:160] for item in _strings(plan.get("image_prompts"), limit=3)]
    fingerprint = hashlib.sha1(f"{scene}|{topic}|{style}|{layout}|{cover}".encode()).hexdigest()[
        :16
    ]
    return {
        "fingerprint": fingerprint,
        "scene": scene,
        "topic": topic[:160],
        "visual_style": style[:120],
        "layout_style": layout[:80],
        "color_palette": _strings(plan.get("color_palette")),
        "cover_prompt": cover,
        "image_prompts": prompts,
        "created_at": stamp,
    }


async def _load(store: Any, account_id: str) -> list[dict[str, Any]]:
    if store is None:
        return []
    try:
        item = await store.aget(_namespace(account_id), _REFERENCES_KEY)
    except Exception:
        return []
    value = getattr(item, "value", None) if item is not None else None
    if not isinstance(value, Mapping):
        return []
    rows = value.get(_REFERENCES_KEY)
    if not isinstance(rows, list):
        return []
    return [dict(row) for row in rows if isinstance(row, Mapping)]


def _reference_text(entry: Mapping[str, Any]) -> str:
    parts = [
        _text(entry.get("scene")),
        _text(entry.get("topic")),
        _text(entry.get("visual_style")),
        _text(entry.get("layout_style")),
        _text(entry.get("cover_prompt")),
        " ".join(_strings(entry.get("image_prompts"), limit=3)),
        " ".join(_strings(entry.get("color_palette"), limit=6)),
    ]
    return " ".join(part for part in parts if part)


async def record_visual_reference(
    store: Any,
    account_id: str,
    visual_plan: Mapping[str, Any] | None,
    *,
    scene: str,
    topic: str,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Append one compact reference; returns the stored entry (None if off/empty)."""
    if not scope_memory_enabled() or store is None or not isinstance(visual_plan, Mapping):
        return None
    plan = visual_plan
    if not (_text(plan.get("cover_prompt")) or _text(plan.get("image_prompts"))):
        return None
    stamp = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    entry = _entry_from_plan(plan, scene=_text(scene), topic=_text(topic), stamp=stamp)
    from backend.services.local_clip import aembed_texts, local_clip_enabled

    if local_clip_enabled():
        try:
            vectors = await aembed_texts([_reference_text(entry)])
            if vectors and vectors[0]:
                entry["embedding"] = [round(float(value), 6) for value in vectors[0]]
        except Exception:
            logger.debug("local CLIP reference embedding skipped", exc_info=True)
    rows = await _load(store, account_id)
    rows = [row for row in rows if row.get("fingerprint") != entry["fingerprint"]]
    rows.append(entry)
    rows = rows[-MAX_REFERENCES:]
    await store.aput(_namespace(account_id), _REFERENCES_KEY, {_REFERENCES_KEY: rows})
    return entry


def _score(entry: Mapping[str, Any], *, scene: str, query_features: set[str]) -> float:
    score = 1.0 if _text(entry.get("scene")) == scene else 0.0
    if query_features:
        haystack = " ".join(
            [
                _text(entry.get("topic")),
                _text(entry.get("cover_prompt")),
                _text(entry.get("visual_style")),
                _text(entry.get("layout_style")),
            ]
        )
        entry_features = _features(haystack)
        if entry_features:
            score += len(query_features & entry_features) / len(query_features)
    return score


async def recall_visual_references(
    store: Any,
    account_id: str,
    *,
    scene: str,
    query: str,
    limit: int = 2,
) -> list[dict[str, Any]]:
    """Return up to ``limit`` scene/query matches, best first."""
    if not scope_memory_enabled() or store is None or limit <= 0:
        return []
    rows = await _load(store, account_id)
    query_text = str(query or "")
    query_features = _features(query_text)
    wanted_scene = _text(scene)
    scoped = [row for row in rows if _text(row.get("scene")) == wanted_scene]
    if scoped:
        rows = scoped

    query_vector: list[float] | None = None
    from backend.services.local_clip import (
        aembed_texts,
        cosine_similarity,
        local_clip_enabled,
    )

    if local_clip_enabled():
        try:
            vectors = await aembed_texts([query_text])
            if vectors and vectors[0]:
                query_vector = vectors[0]
        except Exception:
            logger.debug("local CLIP query embedding skipped", exc_info=True)

    def _row_score(row: Mapping[str, Any]) -> float:
        if query_vector is not None:
            embedding = row.get("embedding")
            if isinstance(embedding, list) and embedding:
                similarity = cosine_similarity(query_vector, embedding)
                scene_bonus = 0.05 if _text(row.get("scene")) == wanted_scene else 0.0
                return max(0.0, similarity) + scene_bonus
        return _score(row, scene=wanted_scene, query_features=query_features)

    scored = [(_row_score(row), index, row) for index, row in enumerate(rows)]
    scored = [item for item in scored if item[0] > 0]
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [dict(row) for _, _, row in scored[:limit]]


def format_visual_references(references: Sequence[Mapping[str, Any]]) -> str:
    """Render recalled references for the designer prompt (bounded)."""
    if not references:
        return ""
    lines = ["## 历史视觉参考（同场景，仅供风格连续性，不是硬约束）"]
    for reference in references:
        topic = _text(reference.get("topic"))[:80]
        style = _text(reference.get("visual_style"))[:60]
        layout = _text(reference.get("layout_style"))[:40]
        cover = _text(reference.get("cover_prompt"))[:120]
        parts = [f"主题：{topic}"] if topic else []
        if style:
            parts.append(f"风格：{style}")
        if layout:
            parts.append(f"版式：{layout}")
        if cover:
            parts.append(f"封面：{cover}")
        if parts:
            lines.append("- " + "；".join(parts))
    return "\n".join(lines)[:1000]
