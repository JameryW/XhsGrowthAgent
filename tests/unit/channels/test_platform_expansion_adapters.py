"""Tests for M21 editorial bundles: Hongguo, Douyin, Bilibili, Zhihu and Weibo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.channels import CanonicalAsset, ChannelDraft, get_default_channel_registry

NEW_PLATFORMS = ("hongguo", "douyin", "bilibili", "zhihu", "weibo")


def _asset(**overrides: object) -> CanonicalAsset:
    data: dict[str, object] = {
        "asset_id": "ast_m21",
        "person_id": "person_m21",
        "owner_user_id": "alice",
        "model_revision": 2,
        "thesis": "把一次深度思考做成不同媒介的原生表达",
        "audience_intent": "独立创作者与小团队",
        "evidence_ids": ("ev_m21",),
        "structured_body": {
            "title": "一思多端：一份母本，多个渠道",
            "summary": "先写清母本，再按渠道语法分别表达，而不是机械复制。",
            "key_points": [
                "先写清母本，再谈分发",
                "每个渠道都有自己的节奏",
                "证据与来源始终可追溯",
            ],
            "tags": ["创作", "知识管理"],
            "ai_generated": True,
        },
    }
    data.update(overrides)
    return CanonicalAsset(**data)  # type: ignore[arg-type]


async def test_registry_exposes_sixteen_channels_including_new_platforms() -> None:
    platforms = {item["platform"] for item in get_default_channel_registry().list_adapters()}
    assert platforms >= {
        "xhs",
        "x",
        "hongguo",
        "douyin",
        "bilibili",
        "zhihu",
        "weibo",
        "own_site",
        "newsletter",
        "wechat_mp",
        "jike",
        "podcast",
        "video",
        "notion",
        "obsidian",
        "github",
    }
    assert len(platforms) == 16
    assert get_default_channel_registry().require("x").__class__.__name__ == "XChannelAdapter"


async def test_hongguo_short_drama_bundle_has_native_structure_and_compliance() -> None:
    adapter = get_default_channel_registry().require("hongguo")
    draft = await adapter.adapt_preview(_asset(), "ch_hg", {})
    assert draft.platform == "hongguo"
    assert draft.format_kind == "hongguo_short_drama_bundle"
    assert len(draft.title) <= 30
    assert draft.metadata["aspect_ratio"] == "9:16"
    assert draft.metadata["recommended_resolution"] == "1080x1920"
    assert draft.metadata["episode_count"] == 3
    assert draft.metadata["target_episode_seconds"] == 90
    assert draft.metadata["total_target_seconds"] == 270
    assert len(draft.metadata["episodes"]) == 3
    assert len(draft.metadata["synopsis"]) >= 100
    assert draft.metadata["ai_generated"] is True
    assert "AI" in draft.metadata["ai_disclosure_note"]
    assert "## 分集大纲" in draft.body
    assert "## 上线资料" in draft.body
    assert "AI 生成" in draft.metadata["ai_disclosure_note"]
    assert "9:16" in draft.body
    verdict = await adapter.check_compliance(draft, "ch_hg")
    assert verdict.allowed is True
    assert "hongguo_vertical_9_16" in verdict.rules_checked
    assert "hongguo_ai_label_required" in verdict.warnings


async def test_hongguo_compliance_blocks_wrong_aspect_or_missing_episode_outline() -> None:
    adapter = get_default_channel_registry().require("hongguo")
    draft = ChannelDraft(
        platform="hongguo",
        binding_id="ch_hg",
        asset_id="ast_bad",
        title="坏草稿",
        body="some body",
        metadata={"aspect_ratio": "16:9", "episodes": []},
        content_digest="0" * 64,
    )
    verdict = await adapter.check_compliance(draft, "ch_hg")
    assert verdict.allowed is False
    assert "hongguo_requires_9_16_aspect_ratio" in verdict.blocking_reasons
    assert "hongguo_missing_episode_outline" in verdict.blocking_reasons
    assert "hongguo_ai_disclosure_unconfirmed" in verdict.warnings


async def test_hongguo_ai_disclosure_is_explicit_when_context_supplies_it() -> None:
    adapter = get_default_channel_registry().require("hongguo")
    base = _asset(structured_body={"title": "无 AI 声明", "key_points": ["一个想法"]})
    draft = await adapter.adapt_preview(base, "ch_hg", {"ai_generated": True})
    assert draft.metadata["ai_generated"] is True
    assert "AI 内容标注" in draft.body
    assert "片头 3 秒" in draft.metadata["ai_disclosure_note"]


async def test_douyin_bundle_has_vertical_script_caption_and_cover() -> None:
    adapter = get_default_channel_registry().require("douyin")
    draft = await adapter.adapt_preview(_asset(), "ch_dy", {})
    assert draft.format_kind == "douyin_video_script"
    assert draft.metadata["aspect_ratio"] == "9:16"
    assert len(draft.metadata["scenes"]) >= 4
    assert draft.metadata["target_duration_seconds"] == sum(
        scene["end_seconds"] - scene["start_seconds"] for scene in draft.metadata["scenes"]
    )
    assert draft.metadata["caption"]
    assert draft.metadata["cover_text"]
    assert "## 发布文案" in draft.body
    assert "## 封面文案" in draft.body
    assert (await adapter.check_compliance(draft, "ch_dy")).allowed is True


async def test_douyin_compliance_blocks_horizontal_or_scene_less_draft() -> None:
    adapter = get_default_channel_registry().require("douyin")
    draft = ChannelDraft(
        platform="douyin",
        binding_id="ch_dy",
        asset_id="ast_bad",
        title="横屏草稿",
        body="正文",
        metadata={"aspect_ratio": "16:9", "scenes": [], "caption": ""},
        content_digest="0" * 64,
    )
    verdict = await adapter.check_compliance(draft, "ch_dy")
    assert verdict.allowed is False
    assert "douyin_requires_9_16_aspect_ratio" in verdict.blocking_reasons
    assert "douyin_missing_script_scenes" in verdict.blocking_reasons
    assert "douyin_missing_caption" in verdict.blocking_reasons


async def test_bilibili_bundle_has_title_limit_chapters_and_script() -> None:
    adapter = get_default_channel_registry().require("bilibili")
    long_title = "标" * 100
    asset = _asset(structured_body={"title": long_title, "key_points": ["要点一", "要点二"]})
    draft = await adapter.adapt_preview(asset, "ch_bili", {})
    assert draft.format_kind == "bilibili_video_kit"
    assert len(draft.title) == 80
    assert draft.metadata["title_limit"] == 80
    chapters = draft.metadata["chapters"]
    assert chapters[0]["timestamp"] == "00:00"
    assert len(chapters) >= 4
    assert "## 章节时间戳" in draft.body
    assert "## 视频简介" in draft.body
    assert (await adapter.check_compliance(draft, "ch_bili")).allowed is True

    too_long = ChannelDraft(
        platform="bilibili",
        binding_id="ch_bili",
        asset_id="ast_bad",
        title="长" * 81,
        body="正文",
        metadata={"chapters": []},
        content_digest="0" * 64,
    )
    verdict = await adapter.check_compliance(too_long, "ch_bili")
    assert verdict.allowed is False
    assert "bilibili_title_over_80_chars" in verdict.blocking_reasons
    assert "bilibili_missing_chapters" in verdict.blocking_reasons


async def test_zhihu_bundle_derives_question_and_argument_sections() -> None:
    adapter = get_default_channel_registry().require("zhihu")
    asset = _asset(structured_body={"key_points": ["论点甲", "论点乙"], "tags": ["个人成长"]})
    draft = await adapter.adapt_preview(asset, "ch_zh", {})
    assert draft.format_kind == "zhihu_answer_essay"
    assert draft.title.endswith("？")
    assert "如何理解" in draft.title
    assert draft.metadata["arguments"] == ["论点甲", "论点乙"]
    assert "## 开篇结论" in draft.body
    assert "## 论证" in draft.body
    assert "### 1. 论点甲" in draft.body
    assert (await adapter.check_compliance(draft, "ch_zh")).allowed is True

    missing = ChannelDraft(
        platform="zhihu",
        binding_id="ch_zh",
        asset_id="ast_bad",
        title="",
        body="正文",
        metadata={"arguments": []},
        content_digest="0" * 64,
    )
    verdict = await adapter.check_compliance(missing, "ch_zh")
    assert verdict.allowed is False
    assert "zhihu_missing_question" in verdict.blocking_reasons
    assert "zhihu_missing_arguments" in verdict.blocking_reasons


async def test_weibo_bundle_uses_native_topic_markers_and_body_limit() -> None:
    adapter = get_default_channel_registry().require("weibo")
    draft = await adapter.adapt_preview(_asset(), "ch_wb", {})
    assert draft.format_kind == "weibo_microblog"
    assert draft.metadata["body_limit"] == 2000
    assert "#创作#" in draft.body and "#知识管理#" in draft.body
    assert len(draft.sections[0]) <= 2000
    assert (await adapter.check_compliance(draft, "ch_wb")).allowed is True

    too_long = ChannelDraft(
        platform="weibo",
        binding_id="ch_wb",
        asset_id="ast_bad",
        title="过长",
        body="长" * 2001,
        sections=["长" * 2001],
        content_digest="0" * 64,
    )
    verdict = await adapter.check_compliance(too_long, "ch_wb")
    assert verdict.allowed is False
    assert "weibo_post_1_exceeds_2000_chars" in verdict.blocking_reasons


@pytest.mark.parametrize("platform", NEW_PLATFORMS)
async def test_new_platforms_export_digest_verified_local_bundles(
    platform: str, tmp_path: Path
) -> None:
    adapter = get_default_channel_registry().require(platform)
    draft = await adapter.adapt_preview(_asset(), f"ch_{platform}", {})
    cfg = {"export_dir": str(tmp_path)}

    published = await adapter.publish_asset(draft, "eff_m21", f"ch_{platform}", config=cfg)
    assert published.status == "confirmed"
    assert published.delivery_mode == "local_export"
    artifact = Path(published.artifact_path)
    assert artifact.is_file()
    assert artifact.name.startswith(f"{platform}_eff_m21")
    meta = json.loads(artifact.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["platform"] == platform
    assert meta["format_kind"] == draft.format_kind
    assert meta["content_digest"] == draft.content_digest
    assert meta["metadata"] == draft.metadata
    assert meta["sections"] == draft.sections
    assert meta["tags"] == draft.tags

    ok = await adapter.reconcile_effect(
        "eff_m21",
        f"ch_{platform}",
        config=cfg,
        expected_digest=draft.content_digest,
    )
    assert ok.status == "confirmed"
    bad = await adapter.reconcile_effect(
        "eff_m21", f"ch_{platform}", config=cfg, expected_digest="deadbeef"
    )
    assert bad.status == "unknown"
    missing = await adapter.publish_asset(draft, "eff_missing", f"ch_{platform}", config={})
    assert missing.status == "failed"
    dry = await adapter.publish_asset(draft, "eff_dry", f"ch_{platform}", config=cfg, dry_run=True)
    assert dry.status == "confirmed"
    assert dry.artifact_path == ""
    metrics = await adapter.sync_metrics(f"ch_{platform}")
    assert metrics.has_data is False
