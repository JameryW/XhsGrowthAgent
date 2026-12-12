"""Refuse a publish replay when an external write may already have happened (ledger #112).

Airlock (arXiv:2611.06727) measures what a replayed long-horizon run costs: a
time-travel rollback that crosses an irreversible write repeats external actions.
This repo has no generic time-travel API, but it does have one deliberate replay
surface — ``POST /publish-retry`` — and the durable effect ledger is the place
that knows whether the previous attempt may have reached the platform.

The rule is deliberately small: a *confirmed* prior effect blocks every replay;
an *unknown* prior effect blocks an unforced replay and allows an explicit
``force`` (the caller has checked the platform).  Prepared/failed records do not
claim an effect, so a normal failed-publish retry stays allowed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "RewindVerdict",
    "evaluate_publish_rewind",
    "evaluate_record",
]

_CONFIRMED = frozenset({"confirmed", "published", "success"})
_UNKNOWN = frozenset({"unknown"})


@dataclass(frozen=True)
class RewindVerdict:
    """One replay decision: block or allow, with the evidence that decided it."""

    blocked: bool
    reason: str
    message: str = ""
    evidence: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "blocked": self.blocked,
            "reason": self.reason,
            "message": self.message,
            "evidence": dict(self.evidence),
        }


def _allow(reason: str) -> RewindVerdict:
    return RewindVerdict(blocked=False, reason=reason)


def evaluate_record(
    record: Mapping[str, Any] | None,
    *,
    force: bool = False,
) -> RewindVerdict:
    """Judge a prior publish record, with no store access (unit-testable core)."""
    if not isinstance(record, Mapping):
        return _allow("no_prior_record")
    status = str(record.get("status") or "").strip().lower()
    evidence = {
        "publish_id": str(record.get("publish_id") or ""),
        "status": status,
        "post_id": str(record.get("post_id") or ""),
    }
    if status in _CONFIRMED:
        return RewindVerdict(
            blocked=True,
            reason="prior_publish_confirmed",
            message="幂等账本显示该内容已发布，禁止回滚重发；请先在小红书核对已有笔记。",
            evidence=evidence,
        )
    if status in _UNKNOWN and not force:
        return RewindVerdict(
            blocked=True,
            reason="prior_publish_unknown",
            message=(
                "幂等账本显示上次提交结果不明，禁止直接重发；"
                "请先核对平台笔记，确认未发布后再带 force=true 重试。"
            ),
            evidence=evidence,
        )
    if status in _UNKNOWN:
        return RewindVerdict(
            blocked=False,
            reason="forced_after_unknown",
            message="人工已强制确认上次未成功，允许重试。",
            evidence=evidence,
        )
    return _allow("prior_record_does_not_claim_effect")


async def evaluate_publish_rewind(
    state: Mapping[str, Any],
    store: Any,
    *,
    force: bool = False,
) -> RewindVerdict:
    """Read the durable publish record and decide whether a retry may run."""
    from backend.agents.publisher import (
        _read_publish_record,
        compute_publish_id,
        publish_is_dry_run,
    )

    if publish_is_dry_run(state):
        return _allow("dry_run")
    record = await _read_publish_record(store, compute_publish_id(state))
    return evaluate_record(record, force=force)
