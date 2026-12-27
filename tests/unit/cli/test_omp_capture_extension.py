"""Static contract tests for the omp Capture Inbox entry points (M5-2)."""

from __future__ import annotations

from pathlib import Path

SRC = (
    Path(__file__).resolve().parents[3] / "backend" / "omp" / "extensions" / "xhsagent-ext" / "src"
)


def test_omp_extension_registers_capture_tools_and_command() -> None:
    index = (SRC / "index.ts").read_text(encoding="utf-8")
    assert 'from "./tools/capture_create.js"' in index
    assert 'from "./tools/capture_distill.js"' in index
    assert 'from "./tools/capture_list.js"' in index
    assert 'from "./tools/capture_proposals.js"' in index
    assert 'from "./commands/xhs_capture.js"' in index
    assert "registerCaptureCreate(pi)" in index
    assert "registerCaptureDistill(pi)" in index
    assert "registerCaptureList(pi)" in index
    assert "registerCaptureProposals(pi)" in index
    assert "registerXhsCaptureCommand(pi)" in index


def test_capture_tools_target_capture_inbox_endpoints() -> None:
    create = (SRC / "tools" / "capture_create.ts").read_text(encoding="utf-8")
    distill = (SRC / "tools" / "capture_distill.ts").read_text(encoding="utf-8")
    listing = (SRC / "tools" / "capture_list.ts").read_text(encoding="utf-8")
    proposals = (SRC / "tools" / "capture_proposals.ts").read_text(encoding="utf-8")
    command = (SRC / "commands" / "xhs_capture.ts").read_text(encoding="utf-8")

    assert 'name: "xhs_capture"' in create
    assert 'post("/captures", body)' in create
    assert 'name: "xhs_capture_distill"' in distill
    assert "/captures/${encodeURIComponent(params.capture_id)}/distill" in distill
    assert 'name: "xhs_capture_list"' in listing
    assert 'get("/captures", query)' in listing
    assert 'name: "xhs_capture_proposals"' in proposals
    assert 'get("/captures/proposals"' in proposals
    assert 'registerCommand("xhs-capture"' in command
    assert 'post("/captures"' in command


def test_omp_extension_can_delegate_service_calls_to_owner() -> None:
    config = (SRC / "config.ts").read_text(encoding="utf-8")
    client = (SRC / "api_client.ts").read_text(encoding="utf-8")
    assert "XHS_OWNER_USER_ID" in config
    assert "ownerUserId" in config
    assert "X-XHS-Owner-User-Id" in client
    assert "config.ownerUserId" in client


def test_omp_extension_registers_personal_growth_cockpit_tools() -> None:
    index = (SRC / "index.ts").read_text(encoding="utf-8")
    for module in (
        "tools/growth_scorecard.js",
        "tools/growth_reviews.js",
        "tools/growth_generate_review.js",
        "tools/adaptive_harness.js",
        "commands/xhs_growth.js",
    ):
        assert module in index
    scorecard = (SRC / "tools" / "growth_scorecard.ts").read_text(encoding="utf-8")
    reviews = (SRC / "tools" / "growth_reviews.ts").read_text(encoding="utf-8")
    generate = (SRC / "tools" / "growth_generate_review.ts").read_text(encoding="utf-8")
    harness = (SRC / "tools" / "adaptive_harness.ts").read_text(encoding="utf-8")
    command = (SRC / "commands" / "xhs_growth.ts").read_text(encoding="utf-8")
    assert 'name: "xhs_growth_scorecard"' in scorecard
    assert 'get("/growth/scorecard"' in scorecard
    assert 'name: "xhs_growth_reviews"' in reviews
    assert 'get("/growth/reviews"' in reviews
    assert 'name: "xhs_growth_generate_review"' in generate
    assert 'post("/growth/reviews/generate"' in generate
    assert 'name: "xhs_adaptive_harness"' in harness
    assert 'get("/growth/adaptive-harness/variant"' in harness
    assert 'registerCommand("xhs-growth"' in command
