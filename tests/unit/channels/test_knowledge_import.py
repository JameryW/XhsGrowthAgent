"""Tests for local knowledge-vault reading and GitHub adapter (M9)."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.channels import CanonicalAsset, get_default_channel_registry
from backend.channels.knowledge.reader import scan_local_markdown
from backend.db import captures as cap_db
from backend.db import personal_identity as pi_db
from backend.services.capture_service import create_capture
from backend.services.knowledge_import import import_channel_signals


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    cap_db._reset_memory_store()
    pi_db._reset_memory_store()


def _write_vault(tmp_path: Path) -> Path:
    (tmp_path / "notes").mkdir(parents=True)
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "notes" / "alpha.md").write_text(
        "---\ntags: [ai, growth]\n---\n# Alpha Title\n\nAlpha body content.\n",
        encoding="utf-8",
    )
    (tmp_path / "beta.markdown").write_text(
        "# Beta Title\n\nBeta body content.\n", encoding="utf-8"
    )
    (tmp_path / ".hidden" / "secret.md").write_text("# Secret\n\nHidden body.", encoding="utf-8")
    (tmp_path / "ignore.txt").write_text("# Not markdown\n\nIgnored.", encoding="utf-8")
    return tmp_path


async def test_scanner_is_bounded_sorted_and_skips_hidden_non_markdown(tmp_path: Path) -> None:
    vault = _write_vault(tmp_path)
    signals = scan_local_markdown(str(vault))
    assert [item["source_ref"] for item in signals] == ["beta.markdown", "notes/alpha.md"]
    assert [item["title"] for item in signals] == ["Beta Title", "Alpha Title"]
    alpha = next(item for item in signals if item["source_ref"] == "notes/alpha.md")
    assert alpha["tags"] == ["ai", "growth"]
    assert alpha["truncated"] is False
    assert len(alpha["content_hash"]) == 64
    assert "Alpha body content." in alpha["content"]

    limited = scan_local_markdown(str(vault), max_files=1)
    assert len(limited) == 1

    with pytest.raises(ValueError, match="does not exist"):
        scan_local_markdown(str(tmp_path / "missing-dir"))


async def test_scanner_truncates_large_files_and_title_falls_back_to_stem(tmp_path: Path) -> None:
    big = tmp_path / "plain.md"
    big.write_text("x" * 600, encoding="utf-8")
    signals = scan_local_markdown(str(tmp_path), max_file_bytes=256)
    assert len(signals) == 1
    item = signals[0]
    assert item["truncated"] is True
    assert len(item["content"].encode("utf-8")) <= 256
    assert item["title"] == "plain"


async def test_github_adapter_registered_and_exports_native_note(tmp_path: Path) -> None:
    reg = get_default_channel_registry()
    assert {row["platform"] for row in reg.list_adapters()} >= {"github", "notion", "obsidian"}
    adapter = reg.require("github")
    asset = CanonicalAsset(
        asset_id="ast_gh",
        person_id="person_1",
        owner_user_id="alice",
        thesis="GitHub knowledge archive",
        evidence_ids=("ev_gh",),
        structured_body={"title": "Archive Note", "key_points": ["Traceable source"]},
    )
    draft = await adapter.adapt_preview(asset, "ch_gh", {})
    assert draft.format_kind == "github_knowledge_note"
    assert draft.body.startswith("---\n")
    assert "GitHub 归档提示" in draft.body
    assert (await adapter.check_compliance(draft, "ch_gh")).allowed is True

    vault = _write_vault(tmp_path)
    assert await adapter.read_signals("ch_gh", {}) == []
    signals = await adapter.read_signals("ch_gh", {"source_dir": str(vault), "max_files": 1})
    assert len(signals) == 1


async def test_import_channel_signals_creates_unverified_vault_captures_idempotently(
    tmp_path: Path,
) -> None:
    vault = _write_vault(tmp_path)
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    binding = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="obsidian",
        account_ref="my-vault",
        display_name="My Vault",
        config={"source_dir": str(vault)},
    )

    first = await import_channel_signals(
        owner_user_id="alice", channel_id=binding.channel_id, limit=10
    )
    assert first is not None
    assert first["platform"] == "obsidian"
    assert first["scanned"] == 2
    assert first["created"] == 2
    assert first["skipped_existing"] == 0
    items = await cap_db.list_capture_items("alice", limit=50)
    assert len(items) == 2
    for item in items:
        assert item.source_kind.value == "vault"
        assert item.trust_class == "external_document"
        assert item.verified is False
        assert item.ttl_seconds == 7 * 24 * 3600
        assert item.source_ref.startswith("knowledge://obsidian/")
        assert "knowledge_vault" in item.tags and "obsidian" in item.tags
        assert item.person_id == identity.person_id

    second = await import_channel_signals(
        owner_user_id="alice", channel_id=binding.channel_id, limit=10
    )
    assert second is not None
    assert second["created"] == 0
    assert second["skipped_existing"] == 2
    assert len(await cap_db.list_capture_items("alice", limit=50)) == 2

    # A changed file gets a new content hash and becomes a new traceable capture.
    alpha = vault / "notes" / "alpha.md"
    alpha.write_text(alpha.read_text(encoding="utf-8") + "\nNew paragraph.\n", encoding="utf-8")
    third = await import_channel_signals(
        owner_user_id="alice", channel_id=binding.channel_id, limit=10
    )
    assert third is not None
    assert third["created"] == 1
    assert third["skipped_existing"] == 1
    assert len(await cap_db.list_capture_items("alice", limit=50)) == 3


async def test_import_validation_and_owner_scope(tmp_path: Path) -> None:
    vault = _write_vault(tmp_path)
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    obsidian = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="obsidian",
        account_ref="vault",
        display_name="Vault",
        config={"source_dir": str(vault)},
    )
    site = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
    )
    missing_dir = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="notion",
        account_ref="notion-notes",
        display_name="Notion",
    )
    bad_dir = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="github",
        account_ref="repo",
        display_name="Repo",
        config={"source_dir": str(tmp_path / "does-not-exist")},
    )

    assert await import_channel_signals(owner_user_id="bob", channel_id=obsidian.channel_id) is None
    assert await import_channel_signals(owner_user_id="alice", channel_id="ch_missing") is None
    with pytest.raises(ValueError, match="does not support"):
        await import_channel_signals(owner_user_id="alice", channel_id=site.channel_id)
    with pytest.raises(ValueError, match="requires source_dir"):
        await import_channel_signals(owner_user_id="alice", channel_id=missing_dir.channel_id)
    with pytest.raises(ValueError, match="does not exist"):
        await import_channel_signals(owner_user_id="alice", channel_id=bad_dir.channel_id)


async def test_vault_capture_direct_creation_is_external_and_unverified() -> None:
    item = await create_capture(
        owner_user_id="alice",
        content="Direct vault note.",
        source_kind=cap_db.CaptureSourceKind.VAULT,
    )
    assert item.trust_class == "external_document"
    assert item.verified is False
    assert item.ttl_seconds == 7 * 24 * 3600
