"""CanonicalAsset and ChannelAdapter SPI contracts (M2-2)."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "CanonicalAsset",
    "ChannelAdapter",
    "ChannelComplianceResult",
    "ChannelDraft",
    "ChannelMetrics",
    "ChannelPlatform",
    "ChannelPublishResult",
    "ReconcileOutcome",
    "compute_draft_digest",
]

ChannelPlatform = Literal[
    "xhs",
    "own_site",
    "newsletter",
    "wechat_mp",
    "jike",
    "x",
    "podcast",
    "video",
    "notion",
    "obsidian",
    "github",
    "hongguo",
    "douyin",
    "bilibili",
    "zhihu",
    "weibo",
]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class CanonicalAsset(BaseModel):
    """Platform-agnostic idea master ('一思多端' single source of truth).

    Frozen so parallel channel adaptation coroutines can only read it and must
    write into isolated per-channel draft artifacts (ADR-0010).
    """

    model_config = ConfigDict(frozen=True)

    asset_id: str = Field(min_length=1, max_length=64)
    person_id: str = Field(min_length=1, max_length=64)
    owner_user_id: str = Field(min_length=1, max_length=128)
    account_id: str = Field(default="", max_length=128)
    source_capture_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    model_revision: int = Field(default=1, ge=1)
    thesis: str = Field(min_length=1, max_length=500)
    structured_body: dict[str, Any] = Field(default_factory=dict)
    visual_concepts: tuple[dict[str, Any], ...] = ()
    audience_intent: str = Field(default="", max_length=500)
    sensitivity: Literal["public", "unlisted", "private"] = "public"
    version: int = Field(default=1, ge=1)
    created_at: str = Field(default_factory=_now_iso)
    updated_at: str = Field(default_factory=_now_iso)


class ChannelDraft(BaseModel):
    """Native channel-adapted draft derived from one CanonicalAsset."""

    platform: ChannelPlatform
    binding_id: str
    asset_id: str
    asset_version: int = 1
    title: str = ""
    body: str = ""
    sections: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    format_kind: str = "markdown"
    metadata: dict[str, Any] = Field(default_factory=dict)
    content_digest: str = ""


class ChannelComplianceResult(BaseModel):
    allowed: bool
    platform: ChannelPlatform
    blocking_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    rules_checked: list[str] = Field(default_factory=list)


class ChannelPublishResult(BaseModel):
    status: Literal["confirmed", "failed", "unknown"]
    platform: ChannelPlatform
    effect_key: str
    external_id: str = ""
    external_ids: list[str] = Field(default_factory=list)
    external_url: str = ""
    artifact_path: str = ""
    content_digest: str = ""
    delivery_mode: str = ""
    error: str = ""
    published_at: str = Field(default_factory=_now_iso)


class ChannelMetrics(BaseModel):
    platform: ChannelPlatform
    binding_id: str
    has_data: bool = False
    impressions: int | None = None
    engagements: int | None = None
    saves_or_shares: int | None = None
    conversions: int | None = None
    cursor: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class ReconcileOutcome(BaseModel):
    status: Literal["confirmed", "failed", "unknown"]
    effect_key: str
    platform: ChannelPlatform
    detail: str = ""
    external_id: str = ""


def compute_draft_digest(title: str, body: str) -> str:
    """Deterministic SHA-256 content digest for publish/reconcile verification."""
    return hashlib.sha256(f"{title}\n---\n{body}".encode()).hexdigest()


class ChannelAdapter(Protocol):
    """Uniform plugin SPI implemented by every channel adapter."""

    platform: ChannelPlatform
    capabilities: frozenset[str]

    async def read_signals(
        self,
        binding_id: str,
        query: Mapping[str, Any],
    ) -> list[dict[str, Any]]: ...

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft: ...

    async def check_compliance(
        self,
        draft: ChannelDraft,
        binding_id: str,
    ) -> ChannelComplianceResult: ...

    async def publish_asset(
        self,
        draft: ChannelDraft,
        effect_key: str,
        binding_id: str,
        *,
        config: Mapping[str, Any] | None = None,
        dry_run: bool = False,
    ) -> ChannelPublishResult: ...

    async def sync_metrics(
        self,
        binding_id: str,
        cursor: str | None = None,
    ) -> ChannelMetrics: ...

    async def reconcile_effect(
        self,
        effect_key: str,
        binding_id: str,
        *,
        config: Mapping[str, Any] | None = None,
        expected_digest: str = "",
    ) -> ReconcileOutcome: ...
