"""Placeholder protocol for image-carrying multimodal search (ledger #70).

No image-bearing search provider exists in the repository today: XHS and web
search results are text-only.  This module defines the typed report and the
single normalization point a future provider adapter must go through.  With no
provider configured the report is explicitly ``checked=False`` with
``reason="provider_not_configured"`` — never a silent empty result that looks
like a successful search.

It is intentionally not wired to trend_scout until a real provider client
exists; a provider is injected by the future caller.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

__all__ = [
    "MultimodalItem",
    "MultimodalSearchProvider",
    "MultimodalSearchReport",
    "UnavailableMultimodalProvider",
    "search_multimodal",
]


class MultimodalSearchProvider(Protocol):
    name: str

    async def search(
        self,
        query: str,
        *,
        limit: int = 5,
    ) -> Sequence[Mapping[str, Any]]: ...


@dataclass(frozen=True)
class MultimodalItem:
    title: str
    url: str
    snippet: str
    image_urls: tuple[str, ...]
    source: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "image_urls": list(self.image_urls),
            "source": self.source,
        }


@dataclass(frozen=True)
class MultimodalSearchReport:
    checked: bool
    provider: str
    items: tuple[MultimodalItem, ...] = ()
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "provider": self.provider,
            "items": [item.as_dict() for item in self.items],
            "reason": self.reason,
        }


class UnavailableMultimodalProvider:
    """Default provider placeholder: it never pretends to have searched."""

    name = "unavailable"

    async def search(
        self,
        query: str,
        *,
        limit: int = 5,
    ) -> Sequence[Mapping[str, Any]]:
        return []


def _text(value: object) -> str:
    return str(value or "").strip()


def _http_urls(value: object) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    urls = []
    for item in value:
        url = _text(item)
        if url.startswith("http://") or url.startswith("https://"):
            urls.append(url)
    return tuple(dict.fromkeys(urls))


def _normalize(
    raw: object,
    *,
    provider: str,
    limit: int,
) -> list[MultimodalItem]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    items: list[MultimodalItem] = []
    for row in raw:
        if not isinstance(row, Mapping):
            continue
        images = _http_urls(row.get("image_urls") or row.get("images"))
        title = _text(row.get("title"))
        url = _text(row.get("url"))
        if not images or not (title or url):
            continue
        items.append(
            MultimodalItem(
                title=title,
                url=url,
                snippet=_text(row.get("snippet"))[:500],
                image_urls=images[:5],
                source=_text(row.get("source")) or provider,
            )
        )
        if len(items) >= max(0, limit):
            break
    return items


async def search_multimodal(
    query: str,
    *,
    provider: MultimodalSearchProvider | None = None,
    limit: int = 5,
) -> MultimodalSearchReport:
    """Run one provider call and normalize image-bearing items (placeholder seam)."""
    provider_name = str(getattr(provider, "name", "") or "unconfigured")
    if provider is None:
        return MultimodalSearchReport(
            checked=False,
            provider=provider_name,
            reason="provider_not_configured",
        )
    if not _text(query):
        return MultimodalSearchReport(
            checked=False,
            provider=provider_name,
            reason="empty_query",
        )
    try:
        raw = await provider.search(query, limit=limit)
    except Exception as exc:
        return MultimodalSearchReport(
            checked=False,
            provider=provider_name,
            reason=f"provider_error:{type(exc).__name__}",
        )
    items = _normalize(raw, provider=provider_name, limit=limit)
    if not items:
        return MultimodalSearchReport(
            checked=False,
            provider=provider_name,
            reason="no_image_results",
        )
    return MultimodalSearchReport(checked=True, provider=provider_name, items=tuple(items))
