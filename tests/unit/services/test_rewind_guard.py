"""Unit tests for the publish replay guard (ledger #112)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from backend.services.rewind_guard import (
    evaluate_publish_rewind,
    evaluate_record,
)


def test_no_record_allows_the_retry() -> None:
    verdict = evaluate_record(None)

    assert verdict.blocked is False
    assert verdict.reason == "no_prior_record"


@pytest.mark.parametrize("status", ["confirmed", "published", "success"])
def test_confirmed_prior_effect_blocks_every_replay(status: str) -> None:
    verdict = evaluate_record({"publish_id": "p1", "status": status, "post_id": "note-1"})

    assert verdict.blocked is True
    assert verdict.reason == "prior_publish_confirmed"
    assert verdict.evidence["post_id"] == "note-1"


def test_unknown_prior_effect_blocks_unforced_retry() -> None:
    verdict = evaluate_record({"publish_id": "p1", "status": "unknown"})

    assert verdict.blocked is True
    assert verdict.reason == "prior_publish_unknown"


def test_unknown_prior_effect_allows_explicit_force() -> None:
    verdict = evaluate_record({"publish_id": "p1", "status": "unknown"}, force=True)

    assert verdict.blocked is False
    assert verdict.reason == "forced_after_unknown"


@pytest.mark.parametrize("status", ["prepared", "in_flight", "failed", ""])
def test_records_that_do_not_claim_an_effect_allow_retry(status: str) -> None:
    verdict = evaluate_record({"publish_id": "p1", "status": status})

    assert verdict.blocked is False
    assert verdict.reason == "prior_record_does_not_claim_effect"


@pytest.mark.asyncio
async def test_dry_run_never_reads_the_ledger() -> None:
    with (
        patch("backend.agents.publisher.publish_is_dry_run", return_value=True),
        patch("backend.agents.publisher._read_publish_record", new_callable=AsyncMock) as read,
    ):
        verdict = await evaluate_publish_rewind({"dry_run": True}, object())

    assert verdict.blocked is False
    assert verdict.reason == "dry_run"
    read.assert_not_awaited()


@pytest.mark.asyncio
async def test_async_wrapper_reads_the_scoped_publish_record() -> None:
    with (
        patch("backend.agents.publisher.publish_is_dry_run", return_value=False),
        patch("backend.agents.publisher.compute_publish_id", return_value="pid-1"),
        patch(
            "backend.agents.publisher._read_publish_record",
            new_callable=AsyncMock,
            return_value={"publish_id": "pid-1", "status": "confirmed"},
        ) as read,
    ):
        verdict = await evaluate_publish_rewind({"account_id": "a"}, object())

    assert verdict.blocked is True
    read.assert_awaited_once()
    assert read.await_args.args[1] == "pid-1"
