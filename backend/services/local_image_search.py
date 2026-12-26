"""Local text-to-image search over user-provided image directories (ledger #70, local subset).

No search provider, API key or network is required: local JPG/PNG/WebP files are
embedded with the local Chinese-CLIP vision encoder and ranked against the CLIP
text embedding of the query.  Embeddings are cached in-process by path, mtime
and size so repeat searches only embed newly added images.

Opt-in ``XHS_LOCAL_CLIP``: off means the index returns an explicit unchecked
report and loads no model.  This module is the local building block for
MMSearch; it is not yet wired into ``trend_scout``.
"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = [
    "LocalImageHit",
    "LocalImageIndex",
    "LocalImageSearchReport",
    "SUPPORTED_IMAGE_EXTENSIONS",
]

SUPPORTED_IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp"})
_MAX_IMAGES = 200

_EmbedTexts = Callable[[Sequence[str]], Awaitable[list[list[float]]]]
_EmbedImages = Callable[[Sequence[Any]], Awaitable[list[list[float]]]]


@dataclass(frozen=True)
class LocalImageHit:
    path: str
    score: float

    def as_dict(self) -> dict[str, Any]:
        return {"path": self.path, "score": self.score}


@dataclass(frozen=True)
class LocalImageSearchReport:
    checked: bool
    items: tuple[LocalImageHit, ...] = ()
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "items": [item.as_dict() for item in self.items],
            "reason": self.reason,
        }


class LocalImageIndex:
    """In-process CLIP index over explicitly supplied local image directories."""

    def __init__(
        self,
        *,
        embed_texts: _EmbedTexts | None = None,
        embed_images: _EmbedImages | None = None,
        max_images: int = _MAX_IMAGES,
    ) -> None:
        self._embed_texts = embed_texts
        self._embed_images = embed_images
        self._max_images = max(1, int(max_images))
        self._cache: dict[str, tuple[int, int, list[float]]] = {}

    def _scan(self, directories: Sequence[str | os.PathLike[str]]) -> list[Path]:
        paths: list[Path] = []
        seen: set[str] = set()
        for raw in directories:
            root = Path(raw).expanduser()
            if not root.is_dir():
                continue
            for path in sorted(root.rglob("*")):
                if len(paths) >= self._max_images:
                    break
                if not path.is_file() or path.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
                    continue
                key = str(path.resolve())
                if key not in seen:
                    seen.add(key)
                    paths.append(path)
        return paths[: self._max_images]

    async def _load_embedders(self) -> tuple[_EmbedTexts | None, _EmbedImages | None]:
        if self._embed_texts is not None and self._embed_images is not None:
            return self._embed_texts, self._embed_images
        from backend.services import local_clip

        return (
            self._embed_texts or local_clip.aembed_texts,
            self._embed_images or local_clip.aembed_images,
        )

    async def _image_vector(
        self,
        path: Path,
        embed_images: _EmbedImages,
        pending: list[Path],
    ) -> list[float] | None:
        stat = path.stat()
        key = str(path.resolve())
        cached = self._cache.get(key)
        if cached is not None and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
            return cached[2]
        pending.append(path)
        return None

    async def _fill_cache(self, pending: list[Path], embed_images: _EmbedImages) -> None:
        if not pending:
            return
        vectors = await embed_images(pending)
        if len(vectors) != len(pending):
            raise RuntimeError("image embedder returned a mismatched vector count")
        for path, vector in zip(pending, vectors, strict=True):
            stat = path.stat()
            self._cache[str(path.resolve())] = (
                stat.st_mtime_ns,
                stat.st_size,
                [float(value) for value in vector],
            )

    async def search(
        self,
        query: str,
        directories: Sequence[str | os.PathLike[str]],
        *,
        limit: int = 5,
    ) -> LocalImageSearchReport:
        """Rank local images against ``query`` using local CLIP embeddings."""
        from backend.services.local_clip import cosine_similarity, local_clip_enabled

        text = str(query or "").strip()
        if not local_clip_enabled() and (self._embed_texts is None or self._embed_images is None):
            return LocalImageSearchReport(checked=False, reason="local_clip_disabled")
        if not text:
            return LocalImageSearchReport(checked=False, reason="empty_query")
        if limit <= 0:
            return LocalImageSearchReport(checked=False, reason="empty_limit")
        paths = self._scan(directories)
        if not paths:
            return LocalImageSearchReport(checked=False, reason="no_local_images")
        embed_texts, embed_images = await self._load_embedders()
        if embed_texts is None or embed_images is None:
            return LocalImageSearchReport(checked=False, reason="embedder_unavailable")

        try:
            pending: list[Path] = []
            for path in paths:
                await self._image_vector(path, embed_images, pending)
            await self._fill_cache(pending, embed_images)
            query_vectors = await embed_texts([text])
        except Exception as exc:
            return LocalImageSearchReport(
                checked=False,
                reason=f"embedding_failed:{type(exc).__name__}",
            )
        if not query_vectors or not query_vectors[0]:
            return LocalImageSearchReport(checked=False, reason="empty_query_embedding")
        query_vector = query_vectors[0]

        hits: list[LocalImageHit] = []
        for path in paths:
            cached = self._cache.get(str(path.resolve()))
            if cached is None:
                continue
            score = cosine_similarity(query_vector, cached[2])
            hits.append(LocalImageHit(path=str(path), score=round(score, 6)))
        hits.sort(key=lambda hit: (-hit.score, hit.path))
        return LocalImageSearchReport(checked=True, items=tuple(hits[:limit]))
