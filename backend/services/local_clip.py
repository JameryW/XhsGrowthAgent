"""Local Chinese-CLIP embeddings for text + image search (ledger #64/#70, local-first).

No API key and no remote embedding service: this module lazily loads the
Apache-2.0 ``OFA-Sys/chinese-clip-vit-base-patch16`` checkpoint from the local
HuggingFace cache (``HF_HOME``; first use may populate it via ``HF_ENDPOINT``)
and runs CPU inference with the already-installed torch/transformers stack.

Opt-in ``XHS_LOCAL_CLIP``: unset means callers keep their existing token-only
behaviour and no model is loaded.  Inference is synchronous inside a worker
thread so async callers never block the event loop on model loading.
"""

from __future__ import annotations

import asyncio
import math
import os
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

__all__ = [
    "LOCAL_CLIP_ENV",
    "MODEL_ID",
    "LocalClipUnavailableError",
    "aembed_images",
    "aembed_texts",
    "clear_local_clip_cache",
    "cosine_similarity",
    "embed_images",
    "embed_texts",
    "local_clip_enabled",
    "local_model_dir",
    "model_source",
]

LOCAL_CLIP_ENV = "XHS_LOCAL_CLIP"
MODEL_ID = "OFA-Sys/chinese-clip-vit-base-patch16"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_model_lock = threading.Lock()
_cache: tuple[Any, Any] | None = None


class LocalClipUnavailableError(RuntimeError):
    """Local CLIP weights/dependencies are unavailable; callers fall back explicitly."""


def local_clip_enabled() -> bool:
    """Is the local Chinese-CLIP path switched on?"""
    return os.environ.get(LOCAL_CLIP_ENV, "").strip().lower() in _TRUTHY


def clear_local_clip_cache() -> None:
    """Drop the process-level model cache (tests / memory pressure)."""
    global _cache
    with _model_lock:
        _cache = None


def local_model_dir() -> Path | None:
    """Prefer an explicit local model directory under ``HF_HOME/models`` when present."""
    hf_home = os.environ.get("HF_HOME", "").strip()
    if not hf_home:
        return None
    candidate = Path(hf_home) / "models" / "chinese-clip-vit-base-patch16"
    if (candidate / "config.json").is_file() and (candidate / "pytorch_model.bin").is_file():
        return candidate
    return None


def model_source() -> str:
    """Local model directory if present, else the HuggingFace repo id (cache/mirror)."""
    local = local_model_dir()
    return str(local) if local is not None else MODEL_ID


def _load_model() -> tuple[Any, Any]:
    global _cache
    if _cache is not None:
        return _cache
    with _model_lock:
        if _cache is not None:
            return _cache
        try:
            from transformers import ChineseCLIPModel, ChineseCLIPProcessor

            source = model_source()
            model: Any = ChineseCLIPModel.from_pretrained(source)
            model.eval()
            processor = ChineseCLIPProcessor.from_pretrained(source)
        except Exception as exc:  # pragma: no cover - depends on local weights
            raise LocalClipUnavailableError(
                f"local Chinese-CLIP unavailable ({type(exc).__name__}: {exc})"
            ) from exc
        _cache = (model, processor)
        return _cache


def _normalize_tensor(features: Any) -> Any:
    norms = features.norm(p=2, dim=-1, keepdim=True).clamp_min(1e-12)
    return features / norms


def embed_texts(texts: Sequence[str]) -> list[list[float]]:
    """Return L2-normalised text embeddings; empty input returns ``[]``."""
    cleaned = [str(text or "") for text in texts]
    if not cleaned:
        return []
    import torch

    model, processor = _load_model()
    inputs = processor(text=cleaned, return_tensors="pt", padding=True, truncation=True)
    with torch.inference_mode():
        outputs = model.get_text_features(**inputs)
        normalized = _normalize_tensor(outputs.pooler_output)
    rows: list[list[float]] = normalized.detach().float().cpu().tolist()
    return [[float(value) for value in row] for row in rows]


def _open_image(image: Any) -> Any:
    from PIL import Image

    if isinstance(image, (str, Path)):
        with Image.open(image) as opened:
            return opened.convert("RGB")
    if isinstance(image, Image.Image):
        return image.convert("RGB")
    raise TypeError(f"unsupported local image input: {type(image).__name__}")


def embed_images(images: Sequence[Any]) -> list[list[float]]:
    """Embed local image paths or PIL images into L2-normalised vectors."""
    if not images:
        return []
    import torch

    model, processor = _load_model()
    opened = [_open_image(image) for image in images]
    inputs = processor(images=opened, return_tensors="pt")
    with torch.inference_mode():
        outputs = model.get_image_features(**inputs)
        normalized = _normalize_tensor(outputs.pooler_output)
    rows: list[list[float]] = normalized.detach().float().cpu().tolist()
    return [[float(value) for value in row] for row in rows]


async def aembed_texts(texts: Sequence[str]) -> list[list[float]]:
    """Worker-thread wrapper for :func:`embed_texts`."""
    return await asyncio.to_thread(embed_texts, list(texts))


async def aembed_images(images: Sequence[Any]) -> list[list[float]]:
    """Worker-thread wrapper for :func:`embed_images`."""
    return await asyncio.to_thread(embed_images, list(images))


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    """Cosine similarity of two vectors; malformed/empty inputs score ``0.0``."""
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = 0.0
    left_norm = 0.0
    right_norm = 0.0
    for a, b in zip(left, right, strict=True):
        dot += float(a) * float(b)
        left_norm += float(a) * float(a)
        right_norm += float(b) * float(b)
    denominator = math.sqrt(left_norm) * math.sqrt(right_norm)
    return dot / denominator if denominator > 1e-12 else 0.0
