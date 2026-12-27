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
