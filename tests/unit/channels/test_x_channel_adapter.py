"""Tests for the M21 X (Twitter) adapter: weighted limits, API v2 publish, and local fallback."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from backend.channels import CanonicalAsset, ChannelDraft
from backend.channels.x.adapter import XChannelAdapter, x_weighted_length


def _asset(thesis: str, *, points: list[str] | None = None) -> CanonicalAsset:
    return CanonicalAsset(
        asset_id="ast_x",
        person_id="person_1",
        owner_user_id="alice",
        model_revision=1,
        thesis=thesis,
        structured_body={
            "title": "X thread thesis",
            "key_points": points if points is not None else ["第一条要点"],
            "tags": ["growth", "ai"],
        },
        audience_intent="独立创作者",
    )


async def test_x_weighted_length_counts_cjk_emoji_and_urls() -> None:
    assert x_weighted_length("abc 123") == 7
    assert x_weighted_length("你好") == 4
    assert x_weighted_length("😀") == 2
    assert x_weighted_length("https://example.com/" + "a" * 100) == 23
    assert x_weighted_length("看 https://example.com/x 吗") == x_weighted_length("看  吗") + 23


async def test_x_adapt_fits_weighted_limit_for_cjk_and_long_urls() -> None:
    adapter = XChannelAdapter()
    asset = _asset(
        "核心结论 " + "长" * 180 + " https://example.com/" + "a" * 80,
        points=["要点 " + "中" * 160, "https://example.com/" + "b" * 120],
    )
    asset = asset.model_copy(update={"evidence_ids": ("ev_1", "ev_2")})
    draft = await adapter.adapt_preview(asset, "ch_x", {})
    assert draft.format_kind == "x_thread"
    assert draft.sections
    assert all(x_weighted_length(post) <= 280 for post in draft.sections)
    assert draft.metadata["length_model"] == "x_weighted_v1"
    assert draft.metadata["post_count"] == len(draft.sections)
    assert draft.metadata["max_post_chars"] == 280
    assert (await adapter.check_compliance(draft, "ch_x")).allowed is True


async def test_x_compliance_blocks_overweighted_post() -> None:
    adapter = XChannelAdapter()
    draft = ChannelDraft(
        platform="x",
        binding_id="ch_x",
        asset_id="ast_x",
        title="overlong",
        body="你" * 141,
        sections=["你" * 141],
        content_digest="0" * 64,
    )
    verdict = await adapter.check_compliance(draft, "ch_x")
    assert verdict.allowed is False
    assert "x_post_1_exceeds_280_weighted_chars" in verdict.blocking_reasons
    assert "x_weighted_280_limit" in verdict.rules_checked


async def test_x_local_export_fallback_writes_digest_sidecar(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("X_OAUTH2_ACCESS_TOKEN", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover - must not run
        raise AssertionError(f"unexpected HTTP call: {request.url}")

    adapter = XChannelAdapter(transport=httpx.MockTransport(handler))
    asset = _asset("Local export thread", points=["要点一"])
    draft = await adapter.adapt_preview(asset, "ch_x", {})
    cfg = {"export_dir": str(tmp_path)}
    published = await adapter.publish_asset(draft, "eff_x_local", "ch_x", config=cfg)
    assert published.status == "confirmed"
    assert published.delivery_mode == "local_export"
    artifact = Path(published.artifact_path)
    assert artifact.is_file()
    meta = json.loads(artifact.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["platform"] == "x"
    assert meta["format_kind"] == "x_thread"
    assert meta["metadata"]["length_model"] == "x_weighted_v1"
    assert meta["sections"] == draft.sections

    confirmed = await adapter.reconcile_effect(
        "eff_x_local", "ch_x", config=cfg, expected_digest=draft.content_digest
    )
    assert confirmed.status == "confirmed"
    bad = await adapter.reconcile_effect(
        "eff_x_local", "ch_x", config=cfg, expected_digest="deadbeef"
    )
    assert bad.status == "unknown"


async def test_x_missing_token_and_export_dir_fails_honestly(monkeypatch) -> None:
    monkeypatch.delenv("X_OAUTH2_ACCESS_TOKEN", raising=False)
    adapter = XChannelAdapter()
    draft = await adapter.adapt_preview(_asset("No credentials"), "ch_x", {})
    result = await adapter.publish_asset(draft, "eff_x_none", "ch_x", config={})
    assert result.status == "failed"
    assert result.external_id == ""
    assert "OAuth 2.0 user access token not configured" in result.error


async def test_x_live_thread_publish_via_api_v2(monkeypatch) -> None:
    monkeypatch.setenv("TEST_X_USER_TOKEN", "user-token-123")
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            assert json.loads(request.content)["text"].startswith("1/ ")
            assert "reply" not in json.loads(request.content)
            return httpx.Response(201, json={"data": {"id": "100"}})
        body = json.loads(request.content)
        assert body["reply"] == {"in_reply_to_tweet_id": "100"}
        return httpx.Response(201, json={"data": {"id": "101"}})

    adapter = XChannelAdapter(transport=httpx.MockTransport(handler))
    draft = await adapter.adapt_preview(_asset("Live X thread", points=["一条要点"]), "ch_x", {})
    assert len(draft.sections) == 2
    result = await adapter.publish_asset(
        draft,
        "eff_x_live",
        "ch_x",
        config={"access_token_env": "TEST_X_USER_TOKEN"},
    )
    assert result.status == "confirmed"
    assert result.delivery_mode == "x_api_v2"
    assert result.external_id == "100"
    assert result.external_ids == ["100", "101"]
    assert result.external_url == "https://x.com/i/web/status/100"
    assert len(requests) == 2
    assert str(requests[0].url) == "https://api.x.com/2/tweets"
    assert requests[0].headers["authorization"] == "Bearer user-token-123"
    assert requests[0].headers["content-type"] == "application/json"


async def test_x_partial_thread_is_unknown_not_failed_or_retried() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "reply" not in body:
            return httpx.Response(201, json={"data": {"id": "200"}})
        return httpx.Response(500, json={"errors": [{"message": "backend unavailable"}]})

    adapter = XChannelAdapter(transport=httpx.MockTransport(handler))
    draft = await adapter.adapt_preview(_asset("Partial thread", points=["第二条"]), "ch_x", {})
    result = await adapter.publish_asset(
        draft,
        "eff_x_partial",
        "ch_x",
        config={"oauth2_access_token": "token"},
    )
    assert result.status == "unknown"
    assert result.external_id == "200"
    assert result.external_ids == ["200"]
    assert "partial x thread (1/2 posts)" in result.error
    assert "HTTP 500" in result.error


async def test_x_first_post_rejected_is_failed_without_external_id() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        _ = request
        return httpx.Response(403, json={"title": "Forbidden", "detail": "Missing tweet.write"})

    adapter = XChannelAdapter(transport=httpx.MockTransport(handler))
    draft = await adapter.adapt_preview(_asset("Rejected post"), "ch_x", {})
    result = await adapter.publish_asset(
        draft,
        "eff_x_rejected",
        "ch_x",
        config={"access_token_env": "X_OAUTH2_ACCESS_TOKEN", "oauth2_access_token": "token"},
    )
    assert result.status == "failed"
    assert result.external_id == ""
    assert "HTTP 403" in result.error


async def test_x_transport_error_is_unknown() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection dropped", request=request)

    adapter = XChannelAdapter(transport=httpx.MockTransport(handler))
    draft = await adapter.adapt_preview(_asset("Timeout post"), "ch_x", {})
    result = await adapter.publish_asset(
        draft,
        "eff_x_timeout",
        "ch_x",
        config={"access_token": "token"},
    )
    assert result.status == "unknown"
    assert "transport error" in result.error


async def test_x_reconcile_checks_tweet_existence(monkeypatch) -> None:
    monkeypatch.setenv("X_OAUTH2_ACCESS_TOKEN", "reconcile-token")

    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url).startswith("https://api.x.com/2/tweets/300")
        return httpx.Response(200, json={"data": {"id": "300", "text": "tweet"}})

    adapter = XChannelAdapter(transport=httpx.MockTransport(ok_handler))
    confirmed = await adapter.reconcile_effect(
        "eff_x_recon",
        "ch_x",
        config={"tweet_id": "300"},
    )
    assert confirmed.status == "confirmed"
    assert confirmed.external_id == "300"

    missing_adapter = XChannelAdapter(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(404, json={"title": "Not Found"})
        )
    )
    missing = await missing_adapter.reconcile_effect(
        "eff_x_recon",
        "ch_x",
        config={"tweet_id": "404"},
    )
    assert missing.status == "failed"


async def test_x_invalid_access_token_env_name_fails_without_http() -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover - must not run
        raise AssertionError(f"unexpected HTTP call: {request.url}")

    adapter = XChannelAdapter(transport=httpx.MockTransport(handler))
    draft = await adapter.adapt_preview(_asset("Bad env name"), "ch_x", {})
    result = await adapter.publish_asset(
        draft,
        "eff_x_badenv",
        "ch_x",
        config={"access_token_env": "bad-name"},
    )
    assert result.status == "failed"
    assert "invalid access_token_env" in result.error
