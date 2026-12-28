"""Unit tests for generalized ChannelCredential SPI (M2-1)."""

from __future__ import annotations

from pathlib import Path

from backend.services.credentials import (
    CHANNEL_READ_SCOPE,
    CHANNEL_WRITE_SCOPE,
    resolve_channel_credential,
)


async def test_xhs_credential_never_falls_back_when_account_row_exists(monkeypatch) -> None:
    monkeypatch.setenv("XHS_COOKIE", "a1=env_global; web_session=env_sess")

    async def _empty_account_row(_account_id: str) -> dict[str, str]:
        return {"XHS_COOKIE": ""}

    async def _no_profile(_account_id: str) -> str:
        return ""

    cred = await resolve_channel_credential(
        "xhs",
        "ch_1",
        "acc_1",
        xhs_credential_reader=_empty_account_row,
        xhs_profile_reader=_no_profile,
    )
    assert cred.platform == "xhs"
    assert cred.usable is False
    assert cred.scopes == ()


async def test_own_site_and_unconfigured_channel_scopes(tmp_path: Path) -> None:
    site = await resolve_channel_credential(
        "own_site",
        "ch_site",
        "blog",
        {"export_dir": str(tmp_path)},
    )
    assert site.usable is True
    assert CHANNEL_READ_SCOPE in site.scopes
    assert CHANNEL_WRITE_SCOPE in site.scopes

    wechat = await resolve_channel_credential("wechat_mp", "ch_wx", "mp1", {})
    assert wechat.usable is False
    assert wechat.scopes == ()


async def test_x_credentials_require_user_token_or_local_export(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("X_OAUTH2_ACCESS_TOKEN", raising=False)
    missing = await resolve_channel_credential("x", "ch_x", "@alice", {})
    assert missing.usable is False
    assert missing.scopes == ()

    # An app_id / app-only config cannot publish to X.
    app_only = await resolve_channel_credential("x", "ch_x", "@alice", {"app_id": "app-id"})
    assert app_only.usable is False

    local = await resolve_channel_credential("x", "ch_x", "@alice", {"export_dir": str(tmp_path)})
    assert local.usable is True
    assert CHANNEL_READ_SCOPE in local.scopes and CHANNEL_WRITE_SCOPE in local.scopes
    assert local.metadata["mode"] == "local_export"

    monkeypatch.setenv("X_OAUTH2_ACCESS_TOKEN", "user-context-token")
    live = await resolve_channel_credential("x", "ch_x", "@alice", {})
    assert live.usable is True
    assert CHANNEL_WRITE_SCOPE in live.scopes
    assert live.metadata["mode"] == "x_api_v2_user_context"
    assert live.metadata["auth"] == "oauth2_bearer"
    assert live.source == "env:X_OAUTH2_ACCESS_TOKEN"

    direct = await resolve_channel_credential(
        "x", "ch_x", "@alice", {"access_token": "direct-token"}
    )
    assert direct.usable is True
    assert direct.source == "binding_config"


async def test_new_local_bundle_platforms_report_usable_only_with_export_dir(
    tmp_path: Path,
) -> None:
    for platform in ("hongguo", "douyin", "bilibili", "zhihu", "weibo", "podcast"):
        missing = await resolve_channel_credential(platform, f"ch_{platform}", "acct", {})
        assert missing.usable is False
        assert missing.metadata["mode"] == "local_export"
        configured = await resolve_channel_credential(
            platform, f"ch_{platform}", "acct", {"export_dir": str(tmp_path)}
        )
        assert configured.usable is True
        assert CHANNEL_READ_SCOPE in configured.scopes
        assert CHANNEL_WRITE_SCOPE in configured.scopes
