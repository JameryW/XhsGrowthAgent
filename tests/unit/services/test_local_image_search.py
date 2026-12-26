"""Local text-to-image search over user directories (ledger #70 local subset)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from backend.services import local_clip
from backend.services.local_image_search import LocalImageIndex


def _make_files(root: Path) -> None:
    (root / "sub").mkdir()
    (root / "a.jpg").write_bytes(b"a")
    (root / "sub" / "b.PNG").write_bytes(b"b")
    (root / "notes.txt").write_text("not an image", encoding="utf-8")


def _fake_embedders(calls: dict[str, list[Any]]):
    async def embed_images(paths: list[Any]) -> list[list[float]]:
        calls.setdefault("images", []).append([Path(path).name for path in paths])
        vectors = []
        for path in paths:
            name = Path(path).name.lower()
            vectors.append([1.0, 0.0] if name.startswith("a") else [0.0, 1.0])
        return vectors

    async def embed_texts(texts: list[str]) -> list[list[float]]:
        calls.setdefault("texts", []).append(list(texts))
        return [[1.0, 0.0] for _ in texts]

    return embed_texts, embed_images


@pytest.mark.asyncio
async def test_switch_off_returns_unchecked_without_loading_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(local_clip.LOCAL_CLIP_ENV, raising=False)
    _make_files(tmp_path)

    report = await LocalImageIndex().search("川西", [tmp_path])

    assert report.checked is False
    assert report.reason == "local_clip_disabled"


@pytest.mark.asyncio
async def test_rank_local_images_and_cache_embeddings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(local_clip.LOCAL_CLIP_ENV, "1")
    _make_files(tmp_path)
    calls: dict[str, list[Any]] = {}
    embed_texts, embed_images = _fake_embedders(calls)
    index = LocalImageIndex(embed_texts=embed_texts, embed_images=embed_images)

    first = await index.search("川西", [tmp_path], limit=2)
    second = await index.search("川西自驾", [tmp_path], limit=1)

    assert first.checked is True
    assert [Path(hit.path).name for hit in first.items] == ["a.jpg", "b.PNG"]
    assert first.items[0].score == pytest.approx(1.0)
    assert first.items[1].score == pytest.approx(0.0)
    assert len(second.items) == 1
    assert Path(second.items[0].path).name == "a.jpg"
    assert len(calls["images"]) == 1, "second search reuses cached image vectors"
    assert len(calls["texts"]) == 2


@pytest.mark.asyncio
async def test_empty_query_missing_dirs_and_no_images_are_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(local_clip.LOCAL_CLIP_ENV, "1")
    calls: dict[str, list[Any]] = {}
    embed_texts, embed_images = _fake_embedders(calls)
    index = LocalImageIndex(embed_texts=embed_texts, embed_images=embed_images)

    blank = await index.search("   ", [tmp_path])
    missing = await index.search("川西", [tmp_path / "does-not-exist"])
    empty = await index.search("川西", [tmp_path])

    assert blank.reason == "empty_query"
    assert missing.reason == "no_local_images"
    assert empty.reason == "no_local_images"


@pytest.mark.asyncio
async def test_embedding_failure_is_reported_not_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(local_clip.LOCAL_CLIP_ENV, "1")
    _make_files(tmp_path)

    async def broken_images(paths):
        return [[1.0]]  # mismatched count for two images

    index = LocalImageIndex(
        embed_texts=_fake_embedders({})[0],
        embed_images=broken_images,
    )

    report = await index.search("川西", [tmp_path])

    assert report.checked is False
    assert report.reason == "embedding_failed:RuntimeError"
