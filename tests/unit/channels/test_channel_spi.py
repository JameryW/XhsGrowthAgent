"""Unit tests for ChannelAdapter SPI implementations (M2-2)."""

from __future__ import annotations

from pathlib import Path

from backend.channels import CanonicalAsset, get_default_channel_registry


def _sample_asset() -> CanonicalAsset:
    return CanonicalAsset(
        asset_id="ast_1",
        person_id="person_1",
        owner_user_id="alice",
        model_revision=2,
        thesis="确定性内核是个人 AI 系统的护城河",
        structured_body={
            "title": "为什么确定性内核比炫技提示词更值钱？这是我踩坑半年后的真实总结",
            "summary": "个人增长系统需要可恢复、可审计的内核。",
            "key_points": [
                "状态权威必须唯一，事件仅作遥测",
                "所有外部写操作都必须经由幂等账本",
                "自有阵地是对冲单平台封号风险的底座",
            ],
            "tags": ["AI", "个人增长"],
        },
        evidence_ids=("ev_1",),
        audience_intent="想搭建长期个人系统的创作者",
    )


async def test_registry_adapts_native_formats_per_channel() -> None:
    reg = get_default_channel_registry()
    asset = _sample_asset()

    xhs = reg.require("xhs")
    xhs_draft = await xhs.adapt_preview(asset, "ch_xhs", {"niche": "AI"})
    assert len(xhs_draft.title) <= 20
    assert (await xhs.check_compliance(xhs_draft, "ch_xhs")).allowed is True

    site = reg.require("own_site")
    site_draft = await site.adapt_preview(asset, "ch_site", {})
    assert site_draft.body.startswith("---\n")
    assert "ev_1" in site_draft.body
    assert (await site.check_compliance(site_draft, "ch_site")).allowed is True

    wx = reg.require("wechat_mp")
    wx_draft = await wx.adapt_preview(asset, "ch_wx", {})
    assert "## 01｜" in wx_draft.body
    assert (await wx.check_compliance(wx_draft, "ch_wx")).allowed is True

    x_adapter = reg.require("x")
    x_draft = await x_adapter.adapt_preview(asset, "ch_x", {})
    assert all(len(post) <= 280 for post in x_draft.sections)
    assert (await x_adapter.check_compliance(x_draft, "ch_x")).allowed is True


async def test_own_site_publish_and_digest_reconcile(tmp_path: Path) -> None:
    reg = get_default_channel_registry()
    site = reg.require("own_site")
    draft = await site.adapt_preview(_sample_asset(), "ch_site", {})
    cfg = {"export_dir": str(tmp_path)}

    missing = await site.reconcile_effect(
        "ceff_missing", "ch_site", config=cfg, expected_digest=draft.content_digest
    )
    assert missing.status == "failed"

    published = await site.publish_asset(draft, "ceff_ok", "ch_site", config=cfg)
    assert published.status == "confirmed"
    assert Path(published.artifact_path).is_file()

    ok = await site.reconcile_effect(
        "ceff_ok", "ch_site", config=cfg, expected_digest=draft.content_digest
    )
    assert ok.status == "confirmed"

    bad_digest = await site.reconcile_effect(
        "ceff_ok", "ch_site", config=cfg, expected_digest="deadbeef"
    )
    assert bad_digest.status == "unknown"
