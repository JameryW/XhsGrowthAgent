"""Placeholder multimodal search protocol (ledger #70)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pytest

from backend.services.multimodal_search import (
    UnavailableMultimodalProvider,
    search_multimodal,
)


class _FakeProvider:
    name = "fake-mm"

    def __init__(self, rows: Sequence[Mapping[str, Any]] | None = None, *, error=None) -> None:
        self.rows = list(rows or [])
        self.error = error
        self.calls: list[tuple[str, int]] = []

    async def search(self, query: str, *, limit: int = 5):
        self.calls.append((query, limit))
        if self.error is not None:
            raise self.error
        return self.rows


@pytest.mark.asyncio
async def test_no_provider_is_explicitly_unchecked() -> None:
    report = await search_multimodal("川西自驾")

    assert report.checked is False
    assert report.reason == "provider_not_configured"
    assert report.items == ()


@pytest.mark.asyncio
async def test_placeholder_provider_does_not_pretend_to_search() -> None:
    report = await search_multimodal("川西", provider=UnavailableMultimodalProvider())

    assert report.checked is False
    assert report.reason == "no_image_results"


@pytest.mark.asyncio
async def test_image_results_are_normalized_and_capped() -> None:
    provider = _FakeProvider(
        [
            {
                "title": "川西路线",
                "url": "https://example.com/a",
                "snippet": "带图攻略",
                "image_urls": ["https://img.example/a.jpg", "ftp://bad"],
            },
            {"title": "无图结果", "url": "https://example.com/b"},
            {
                "title": "第二条",
                "snippet": "图片",
                "images": ["http://img.example/b.jpg"],
                "source": "other",
            },
        ]
    )

    report = await search_multimodal("川西 路线", provider=provider, limit=1)

    assert provider.calls == [("川西 路线", 1)]
    assert report.checked is True
    assert report.reason == ""
    assert len(report.items) == 1
    item = report.items[0]
    assert item.title == "川西路线"
    assert item.image_urls == ("https://img.example/a.jpg",)
    assert item.source == "fake-mm"


@pytest.mark.asyncio
async def test_blank_query_and_provider_errors_are_reported() -> None:
    provider = _FakeProvider(error=RuntimeError("upstream down"))

    blank = await search_multimodal("  ", provider=provider)
    failed = await search_multimodal("川西", provider=provider)

    assert blank.checked is False
    assert blank.reason == "empty_query"
    assert failed.checked is False
    assert failed.reason == "provider_error:RuntimeError"
