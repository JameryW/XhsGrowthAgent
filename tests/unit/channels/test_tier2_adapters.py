"""Tests for Tier 2 local bundle adapters (M5-4): podcast, video, notion, obsidian."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.channels import CanonicalAsset, ChannelDraft, get_default_channel_registry
from backend.channels.knowledge.adapter import KnowledgeVaultAdapter


def _asset() -> CanonicalAsset:
    return CanonicalAsset(
        asset_id="ast_t2",
        person_id="person_t2",
        owner_user_id="alice",
        model_revision=3,
        thesis="把一次深度思考做成播客、短视频与知识卡片三种原生表达",
        audience_intent="独立创作者",
        evidence_ids=("ev_t2",),
        source_capture_ids=("cap_t2",),
        structured_body={
            "title": "一思多端：从一段思考到三种内容",
            "summary": "同一母本，不同媒介语法。",
            "key_points": [
                "先写清母本，再谈分发",
                "每个渠道都有自己的节奏",
                "证据与来源始终可追溯",
            ],
            "tags": ["创作", "知识管理"],
        },
    )


async def test_registry_exposes_all_tier2_platforms() -> None:
    platforms = {item["platform"] for item in get_default_channel_registry().list_adapters()}
    assert platforms >= {"podcast", "video", "notion", "obsidian"}


async def test_podcast_bundle_has_chapters_show_notes_and_duration() -> None:
    adapter = get_default_channel_registry().require("podcast")
    draft = await adapter.adapt_preview(_asset(), "ch_pod", {})
    assert draft.format_kind == "podcast_episode_bundle"
    assert draft.title
    assert "## Show Notes" in draft.body
    assert "ev_t2" in draft.body
    assert draft.metadata["chapters"][0] == {"label": "开场", "start_seconds": 0}
    assert len(draft.metadata["chapters"]) == 4
    assert draft.metadata["estimated_duration_seconds"] >= 30
    assert draft.sections[0].startswith("今天想聊")
    assert (await adapter.check_compliance(draft, "ch_pod")).allowed is True


async def test_video_storyboard_has_hook_points_cta_and_aspect_ratio() -> None:
    adapter = get_default_channel_registry().require("video")
    draft = await adapter.adapt_preview(_asset(), "ch_vid", {})
    assert draft.format_kind == "short_video_storyboard"
    shots = draft.metadata["shots"]
    assert len(shots) == 5  # hook + 3 points + CTA
    assert shots[0]["voiceover"] == _asset().thesis
    assert draft.metadata["aspect_ratio"] == "9:16"
    assert draft.metadata["total_duration_seconds"] == sum(s["duration_seconds"] for s in shots)
    assert "Shot 1" in draft.body and "Shot 5" in draft.body
    assert (await adapter.check_compliance(draft, "ch_vid")).allowed is True


async def test_knowledge_vaults_export_frontmatter_and_platform_native_hints() -> None:
    reg = get_default_channel_registry()
    obsidian = await reg.require("obsidian").adapt_preview(_asset(), "ch_obs", {})
    notion = await reg.require("notion").adapt_preview(_asset(), "ch_not", {})

    assert obsidian.body.startswith("---\n")
    assert "asset_id: ast_t2" in obsidian.body
    assert "evidence_ids:" in obsidian.body and "ev_t2" in obsidian.body
    assert "[[Personal Brain]]" in obsidian.body
    assert obsidian.metadata["backlinks"] == ["Personal Brain", "Canonical Assets"]
    assert "Notion 导入提示" in notion.body
    assert notion.format_kind == "notion_knowledge_note"
    assert (await reg.require("obsidian").check_compliance(obsidian, "ch_obs")).allowed is True
    assert (await reg.require("notion").check_compliance(notion, "ch_not")).allowed is True


async def test_knowledge_vault_rejects_unknown_platform() -> None:
    with pytest.raises(ValueError):
        KnowledgeVaultAdapter("podcast")


@pytest.mark.parametrize("platform", ["podcast", "video", "notion", "obsidian"])
async def test_tier2_local_export_publish_and_digest_reconcile(
    platform: str, tmp_path: Path
) -> None:
    adapter = get_default_channel_registry().require(platform)
    draft = await adapter.adapt_preview(_asset(), f"ch_{platform}", {})
    cfg = {"export_dir": str(tmp_path)}

    published = await adapter.publish_asset(draft, "eff_t2", f"ch_{platform}", config=cfg)
    assert published.status == "confirmed"
    artifact = Path(published.artifact_path)
    assert artifact.is_file()
    assert artifact.name.startswith(f"{platform}_eff_t2")
    meta = json.loads(artifact.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["platform"] == platform
    assert meta["content_digest"] == draft.content_digest

    ok = await adapter.reconcile_effect(
        "eff_t2", f"ch_{platform}", config=cfg, expected_digest=draft.content_digest
    )
    assert ok.status == "confirmed"
    bad = await adapter.reconcile_effect(
        "eff_t2", f"ch_{platform}", config=cfg, expected_digest="deadbeef"
    )
    assert bad.status == "unknown"

    missing = await adapter.publish_asset(draft, "eff_missing", f"ch_{platform}", config={})
    assert missing.status == "failed"
    dry = await adapter.publish_asset(draft, "eff_dry", f"ch_{platform}", config=cfg, dry_run=True)
    assert dry.status == "confirmed"
    assert dry.artifact_path == ""

    metrics = await adapter.sync_metrics(f"ch_{platform}")
    assert metrics.has_data is False


async def test_tier2_compliance_uses_shared_lexicon_and_blocks_empty_body() -> None:
    adapter = get_default_channel_registry().require("podcast")
    unsafe = ChannelDraft(
        platform="podcast",
        binding_id="ch_pod",
        asset_id="ast_bad",
        title="全网第一绝对有效",
        body="保证日入万元，点击私信微信购买",
        content_digest="0" * 64,
    )
    verdict = await adapter.check_compliance(unsafe, "ch_pod")
    assert verdict.allowed is False
    assert any(reason.startswith("lexicon_hit:") for reason in verdict.blocking_reasons)

    empty = ChannelDraft(
        platform="podcast",
        binding_id="ch_pod",
        asset_id="ast_empty",
        title="Empty",
        body="   ",
        content_digest="0" * 64,
    )
    empty_verdict = await adapter.check_compliance(empty, "ch_pod")
    assert "empty_draft_body" in empty_verdict.blocking_reasons
