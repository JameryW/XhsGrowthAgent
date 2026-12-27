"""Tests for the Personal Growth CLI commands (M18)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from backend.cli.main import app
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import channel_metrics as cm_db
from backend.db import creator_agent as ca_repo_db
from backend.db import growth_scorecard as gs_db
from backend.db import personal_identity as pi_db
from backend.scheduler import store as sched_store
from backend.services.capture_service import create_capture


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()
    gs_db._reset_memory_store()
    ca_repo_db._reset_memory_store()
    cm_db._reset_memory_store()


def _json_from_output(output: str) -> object:
    start = output.find("{")
    list_start = output.find("[")
    if list_start >= 0 and (start < 0 or list_start < start):
        start = list_start
    assert start >= 0, output
    return json.loads(output[start:].strip())


def test_scorecard_cli_honest_empty_state_json() -> None:
    result = CliRunner().invoke(
        app,
        ["scorecard", "--owner", "cli-user", "--period-days", "30", "--json"],
    )
    assert result.exit_code == 0, result.output
    payload = _json_from_output(result.output)
    assert payload["period_days"] == 30
    assert payload["has_any_data"] is False
    assert payload["composite_score"] is None
    assert set(payload["dimensions"]) == {
        "cognitive_compounding",
        "cross_channel_reach",
        "relationship_trust",
        "personal_leverage_roi",
    }


def test_generate_review_and_reviews_cli() -> None:
    runner = CliRunner()
    empty = runner.invoke(app, ["reviews", "--owner", "cli-user"])
    assert empty.exit_code == 0
    assert "No periodic reviews yet" in empty.output

    generated = runner.invoke(
        app,
        ["generate-review", "--owner", "cli-user", "--period-days", "7", "--json"],
    )
    assert generated.exit_code == 0, generated.output
    review = _json_from_output(generated.output)
    assert review["review_id"].startswith("rev_")
    assert review["snapshot_id"].startswith("snap_")
    assert "# Growth Review (7d)" in review["markdown_brief"]

    listed = runner.invoke(app, ["reviews", "--owner", "cli-user", "--json"])
    assert listed.exit_code == 0, listed.output
    rows = _json_from_output(listed.output)
    assert [row["review_id"] for row in rows] == [review["review_id"]]


def test_adaptive_harness_cli_reports_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = CliRunner()
    monkeypatch.delenv("XHS_ADAPTIVE_HARNESS", raising=False)
    closed = runner.invoke(app, ["adaptive-harness", "--json"])
    assert closed.exit_code == 0, closed.output
    closed_data = _json_from_output(closed.output)
    assert closed_data["allowed"] is False
    assert closed_data["gate"]["status"] == "awaiting_opt_in"
    assert closed_data["policy_spec"] == "backend.harness.adaptive:make_growth_budget_policy"

    monkeypatch.setenv("XHS_ADAPTIVE_HARNESS", "1")
    opened = runner.invoke(app, ["adaptive-harness", "--json"])
    assert opened.exit_code == 0, opened.output
    opened_data = _json_from_output(opened.output)
    assert opened_data["allowed"] is True
    assert opened_data["policy_available"] is True
    assert opened_data["gate"]["status"] == "enabled_for_ab"


def test_archive_export_and_restore_cli_roundtrip(tmp_path: Path) -> None:
    capture = asyncio.run(create_capture(owner_user_id="cli-user", content="CLI archive note."))
    archive_path = tmp_path / "archive.json"
    runner = CliRunner()

    exported = runner.invoke(
        app,
        [
            "archive-export",
            "--owner",
            "cli-user",
            "--output",
            str(archive_path),
        ],
    )
    assert exported.exit_code == 0, exported.output
    assert "Portable Archive Exported" in exported.output
    assert "SHA-256: valid" in exported.output
    archive = json.loads(archive_path.read_text(encoding="utf-8"))
    assert archive["manifest"]["format_version"] == 2
    assert capture.capture_id in archive["files"]["captures.jsonl"]

    # Dry-run (default) must not write to the target owner.
    dry = runner.invoke(
        app,
        ["archive-restore", str(archive_path), "--owner", "restored-owner", "--json"],
    )
    assert dry.exit_code == 0, dry.output
    dry_report = _json_from_output(dry.output)
    assert dry_report["dry_run"] is True
    assert dry_report["captures"]["restored"] == 1
    assert asyncio.run(pi_db.get_personal_identity_by_owner("restored-owner")) is None

    applied = runner.invoke(
        app,
        ["archive-restore", str(archive_path), "--owner", "restored-owner", "--apply", "--json"],
    )
    assert applied.exit_code == 0, applied.output
    applied_report = _json_from_output(applied.output)
    assert applied_report["dry_run"] is False
    assert applied_report["captures"]["restored"] == 1
    restored_identity = asyncio.run(pi_db.get_personal_identity_by_owner("restored-owner"))
    assert restored_identity is not None
    restored_capture = asyncio.run(
        cap_db.get_capture_item(capture.capture_id, owner_user_id="restored-owner")
    )
    assert restored_capture is not None
    assert restored_capture.owner_user_id == "restored-owner"

    again = runner.invoke(
        app,
        ["archive-restore", str(archive_path), "--owner", "restored-owner", "--apply", "--json"],
    )
    assert again.exit_code == 0, again.output
    again_report = _json_from_output(again.output)
    assert again_report["captures"]["restored"] == 0
    assert again_report["captures"]["skipped_existing"] == 1

    tampered = dict(archive)
    tampered["files"] = {
        **archive["files"],
        "identity.json": archive["files"]["identity.json"] + " ",
    }
    bad_path = tmp_path / "tampered.json"
    bad_path.write_text(json.dumps(tampered), encoding="utf-8")
    rejected = runner.invoke(
        app,
        ["archive-restore", str(bad_path), "--owner", "restored-owner", "--apply"],
    )
    assert rejected.exit_code == 1
    assert "Restore rejected" in rejected.output
