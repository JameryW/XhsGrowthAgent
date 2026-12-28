"""X (Twitter) native thread adapter with X API v2 publishing (M21).

Live publishing uses an OAuth 2.0 *user-context* access token (the app-only
bearer token cannot create posts).  The token is read from binding config
(``access_token`` / ``access_token_env``) or ``X_OAUTH2_ACCESS_TOKEN``; when no
token is configured, the adapter falls back to a digest-verified local export
bundle if ``export_dir`` is set.  Single-post failures are explicit, while a
partial thread or transport timeout is reported as ``unknown`` so the shared
EffectLedger never blindly retries a side effect that may have happened.
"""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Mapping
from typing import Any

import httpx

from backend.channels.local_bundle import LocalBundleChannelAdapter
from backend.channels.protocol import (
    CanonicalAsset,
    ChannelComplianceResult,
    ChannelDraft,
    ChannelPlatform,
    ChannelPublishResult,
    ReconcileOutcome,
    compute_draft_digest,
)

__all__ = ["DEFAULT_X_API_BASE", "DEFAULT_X_TOKEN_ENV", "XChannelAdapter", "x_weighted_length"]

DEFAULT_X_API_BASE = "https://api.x.com/2"
DEFAULT_X_TOKEN_ENV = "X_OAUTH2_ACCESS_TOKEN"
X_MAX_WEIGHTED_CHARS = 280
_URL_RE = re.compile(r"https?://\S+")
_ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


def _plain_weight(text: str) -> int:
    total = 0
    for char in text:
        if char in {"\ufe0e", "\ufe0f"} or unicodedata.combining(char):
            continue
        code = ord(char)
        is_emoji = 0x1F000 <= code <= 0x1FAFF or 0x2600 <= code <= 0x27BF
        is_wide_cjk = unicodedata.east_asian_width(char) in {"W", "F"}
        if is_emoji or is_wide_cjk:
            total += 2
        else:
            total += 1
    return total


def x_weighted_length(text: str) -> int:
    """Conservative X-style weighted length: CJK/fullwidth/emoji=2, URL=23."""
    value = text or ""
    total = 0
    position = 0
    for match in _URL_RE.finditer(value):
        total += _plain_weight(value[position : match.start()])
        total += 23
        position = match.end()
    total += _plain_weight(value[position:])
    return total


def _truncate_weighted(text: str, budget: int) -> str:
    if budget <= 0:
        return ""
    if x_weighted_length(text) <= budget:
        return text
    suffix = "…"
    remaining = budget - x_weighted_length(suffix)
    if remaining <= 0:
        return "…"[:budget]
    kept: list[str] = []
    used = 0
    for char in text:
        weight = _plain_weight(char)
        if used + weight > remaining:
            break
        kept.append(char)
        used += weight
    return "".join(kept).rstrip() + suffix


def _fit_post(prefix: str, content: str, limit: int = X_MAX_WEIGHTED_CHARS) -> str:
    prefix_weight = x_weighted_length(prefix)
    if prefix_weight >= limit:
        return _truncate_weighted(prefix + content, limit)
    return prefix + _truncate_weighted(content, limit - prefix_weight)


def _response_error(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return (response.text or "").strip()[:240] or "empty response body"
    if isinstance(payload, dict):
        errors = payload.get("errors")
        if isinstance(errors, list) and errors:
            parts: list[str] = []
            for item in errors[:3]:
                if isinstance(item, dict):
                    parts.append(str(item.get("message") or item.get("detail") or item))
                else:
                    parts.append(str(item))
            return "; ".join(parts)[:240]
        for key in ("detail", "title", "error"):
            if payload.get(key):
                return str(payload[key])[:240]
    return str(payload)[:240]


class XChannelAdapter(LocalBundleChannelAdapter):
    """Native X thread adapter: OAuth2 user-context live publish or local export."""

    format_kind = "x_thread"
    capabilities: frozenset[str] = frozenset(
        {"adapt", "compliance", "publish", "sync", "reconcile", "local_export"}
    )

    def __init__(
        self,
        platform: ChannelPlatform = "x",
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        api_base: str | None = None,
    ) -> None:
        if platform != "x":
            raise ValueError(f"XChannelAdapter only supports 'x', got {platform!r}")
        super().__init__(platform)
        self._transport = transport
        self._api_base = api_base

    def _resolve_api_base(self) -> str:
        if self._api_base:
            return self._api_base.rstrip("/")
        configured = os.environ.get("X_API_BASE_URL", "").strip()
        return (configured or DEFAULT_X_API_BASE).rstrip("/")

    def _resolve_token(self, config: Mapping[str, Any] | None) -> tuple[str, str]:
        cfg = dict(config or {})
        direct = cfg.get("oauth2_access_token") or cfg.get("access_token")
        if direct is not None and str(direct).strip():
            return str(direct).strip(), "binding_config"
        env_name = str(cfg.get("access_token_env") or DEFAULT_X_TOKEN_ENV).strip()
        if not _ENV_NAME_RE.match(env_name):
            return "", "invalid_access_token_env"
        return os.environ.get(env_name, "").strip(), env_name

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        _ = context
        raw_points = asset.structured_body.get("key_points")
        points = (
            [str(point).strip() for point in raw_points if str(point).strip()]
            if isinstance(raw_points, list)
            else []
        )
        posts = [_fit_post("1/ ", asset.thesis)]
        for index, point in enumerate(points[:5], start=2):
            posts.append(_fit_post(f"{index}/ ", point))
        if asset.evidence_ids:
            posts.append(_fit_post("Evidence: ", ", ".join(asset.evidence_ids[:3])))
        body = "\n\n---\n\n".join(posts)
        raw_tags = asset.structured_body.get("tags") or []
        title = _truncate_weighted(asset.thesis, 60)
        return ChannelDraft(
            platform=self.platform,
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=body,
            sections=posts,
            tags=[str(tag).lstrip("#").strip() for tag in raw_tags if str(tag).strip()],
            format_kind=self.format_kind,
            metadata={
                "post_count": len(posts),
                "max_post_chars": X_MAX_WEIGHTED_CHARS,
                "length_model": "x_weighted_v1",
                "total_weighted_chars": sum(x_weighted_length(post) for post in posts),
            },
            content_digest=compute_draft_digest(title, body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        base = await super().check_compliance(draft, binding_id)
        blocking = list(base.blocking_reasons)
        sections = list(draft.sections) or ([draft.body] if draft.body.strip() else [])
        if not sections:
            blocking.append("x_thread_has_no_posts")
        for index, post in enumerate(sections, start=1):
            if not post.strip():
                blocking.append(f"x_post_{index}_empty")
            elif x_weighted_length(post) > X_MAX_WEIGHTED_CHARS:
                blocking.append(f"x_post_{index}_exceeds_{X_MAX_WEIGHTED_CHARS}_weighted_chars")
        blocking = list(dict.fromkeys(blocking))
        return ChannelComplianceResult(
            allowed=not blocking,
            platform=self.platform,
            blocking_reasons=blocking,
            warnings=list(base.warnings),
            rules_checked=[*base.rules_checked, "x_weighted_280_limit"],
        )

    @staticmethod
    def _failure(
        draft: ChannelDraft,
        effect_key: str,
        digest: str,
        *,
        status: str,
        error: str,
        external_ids: list[str] | None = None,
    ) -> ChannelPublishResult:
        ids = list(external_ids or [])
        return ChannelPublishResult(
            status="failed" if status == "failed" else "unknown",  # type: ignore[arg-type]
            platform="x",
            effect_key=effect_key,
            external_id=ids[0] if ids else "",
            external_ids=ids,
            external_url=f"https://x.com/i/web/status/{ids[0]}" if ids else "",
            content_digest=digest,
            delivery_mode="x_api_v2",
            error=error,
        )

    async def publish_asset(
        self,
        draft: ChannelDraft,
        effect_key: str,
        binding_id: str,
        *,
        config: Mapping[str, Any] | None = None,
        dry_run: bool = False,
    ) -> ChannelPublishResult:
        _ = binding_id
        cfg = dict(config or {})
        digest = draft.content_digest or compute_draft_digest(draft.title, draft.body)
        if dry_run:
            return ChannelPublishResult(
                status="confirmed",
                platform=self.platform,
                effect_key=effect_key,
                external_id=f"dryrun_x_{effect_key}",
                content_digest=digest,
                delivery_mode="dry_run",
            )
        token, token_source = self._resolve_token(cfg)
        if not token:
            if str(cfg.get("export_dir") or "").strip():
                return await super().publish_asset(
                    draft,
                    effect_key,
                    binding_id,
                    config=cfg,
                    dry_run=False,
                )
            detail = (
                f"invalid access_token_env {token_source!r}"
                if token_source == "invalid_access_token_env"
                else (
                    "set X_OAUTH2_ACCESS_TOKEN (or binding access_token_env / access_token), "
                    "or configure export_dir for a local bundle"
                )
            )
            return ChannelPublishResult(
                status="failed",
                platform=self.platform,
                effect_key=effect_key,
                content_digest=digest,
                delivery_mode="x_api_v2",
                error=f"x OAuth 2.0 user access token not configured: {detail}",
            )
        posts = list(draft.sections) or ([draft.body] if draft.body.strip() else [])
        if not posts:
            return ChannelPublishResult(
                status="failed",
                platform=self.platform,
                effect_key=effect_key,
                content_digest=digest,
                delivery_mode="x_api_v2",
                error="x_thread_has_no_posts",
            )
        api_base = self._resolve_api_base()
        try:
            timeout = float(cfg.get("timeout_seconds") or 20.0)
        except (TypeError, ValueError):
            timeout = 20.0
        timeout = max(1.0, min(60.0, timeout))
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "PersonalGrowthOS/0.1",
        }
        created_ids: list[str] = []
        async with httpx.AsyncClient(transport=self._transport, timeout=timeout) as client:
            for post_text in posts:
                payload: dict[str, Any] = {"text": post_text}
                if created_ids:
                    payload["reply"] = {"in_reply_to_tweet_id": created_ids[-1]}
                try:
                    response = await client.post(
                        f"{api_base}/tweets",
                        headers=headers,
                        json=payload,
                    )
                except httpx.HTTPError as exc:
                    prefix = (
                        f"partial x thread ({len(created_ids)}/{len(posts)} posts) and "
                        if created_ids
                        else "x api publish result uncertain; "
                    )
                    return self._failure(
                        draft,
                        effect_key,
                        digest,
                        status="unknown",
                        error=f"{prefix}transport error: {type(exc).__name__}: {exc}",
                        external_ids=created_ids,
                    )
                if 200 <= response.status_code < 300:
                    try:
                        data = response.json()
                    except ValueError:
                        data = {}
                    tweet_id = str((data.get("data") or {}).get("id") or "").strip()
                    if not tweet_id:
                        return self._failure(
                            draft,
                            effect_key,
                            digest,
                            status="unknown",
                            error="x api returned success without a tweet id",
                            external_ids=created_ids,
                        )
                    created_ids.append(tweet_id)
                    continue
                detail = _response_error(response)
                if created_ids:
                    return self._failure(
                        draft,
                        effect_key,
                        digest,
                        status="unknown",
                        error=(
                            f"partial x thread ({len(created_ids)}/{len(posts)} posts): "
                            f"HTTP {response.status_code}: {detail}"
                        ),
                        external_ids=created_ids,
                    )
                if response.status_code in {400, 401, 403, 404, 422, 429}:
                    return self._failure(
                        draft,
                        effect_key,
                        digest,
                        status="failed",
                        error=f"x api publish rejected: HTTP {response.status_code}: {detail}",
                    )
                return self._failure(
                    draft,
                    effect_key,
                    digest,
                    status="unknown",
                    error=f"x api publish result uncertain: HTTP {response.status_code}: {detail}",
                )
        return ChannelPublishResult(
            status="confirmed",
            platform=self.platform,
            effect_key=effect_key,
            external_id=created_ids[0],
            external_ids=created_ids,
            external_url=f"https://x.com/i/web/status/{created_ids[0]}",
            content_digest=digest,
            delivery_mode="x_api_v2",
        )

    async def reconcile_effect(
        self,
        effect_key: str,
        binding_id: str,
        *,
        config: Mapping[str, Any] | None = None,
        expected_digest: str = "",
    ) -> ReconcileOutcome:
        _ = expected_digest
        cfg = dict(config or {})
        token, _token_source = self._resolve_token(cfg)
        tweet_id = str(cfg.get("tweet_id") or "").strip()
        if not tweet_id or not token:
            if str(cfg.get("export_dir") or "").strip() and not tweet_id:
                return await super().reconcile_effect(
                    effect_key,
                    binding_id,
                    config=cfg,
                    expected_digest=expected_digest,
                )
            return ReconcileOutcome(
                status="unknown",
                effect_key=effect_key,
                platform=self.platform,
                detail=(
                    "live X reconcile requires binding config tweet_id and an OAuth 2.0 user token"
                ),
            )
        api_base = self._resolve_api_base()
        try:
            timeout = float(cfg.get("timeout_seconds") or 20.0)
        except (TypeError, ValueError):
            timeout = 20.0
        timeout = max(1.0, min(60.0, timeout))
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=timeout) as client:
                response = await client.get(
                    f"{api_base}/tweets/{tweet_id}",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/json",
                        "User-Agent": "PersonalGrowthOS/0.1",
                    },
                    params={"tweet.fields": "id,text"},
                )
        except httpx.HTTPError as exc:
            return ReconcileOutcome(
                status="unknown",
                effect_key=effect_key,
                platform=self.platform,
                detail=f"x reconcile transport error: {type(exc).__name__}: {exc}",
            )
        if 200 <= response.status_code < 300:
            try:
                data = response.json()
            except ValueError:
                data = {}
            remote_id = str((data.get("data") or {}).get("id") or "").strip()
            if remote_id == tweet_id:
                return ReconcileOutcome(
                    status="confirmed",
                    effect_key=effect_key,
                    platform=self.platform,
                    external_id=tweet_id,
                    detail="tweet exists on X",
                )
            return ReconcileOutcome(
                status="unknown",
                effect_key=effect_key,
                platform=self.platform,
                detail="x api response did not contain the expected tweet id",
            )
        if response.status_code == 404:
            return ReconcileOutcome(
                status="failed",
                effect_key=effect_key,
                platform=self.platform,
                detail="tweet not found on X",
            )
        return ReconcileOutcome(
            status="unknown",
            effect_key=effect_key,
            platform=self.platform,
            detail=f"x reconcile failed: HTTP {response.status_code}: {_response_error(response)}",
        )
