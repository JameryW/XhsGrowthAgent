"""Publish gate node — the human authorisation a real publish always needs.

The evaluator's "publisher" verdict answers a *quality* question: is this
content good enough to post?  It is not the authorisation to post it.  Those
were the same event until P2a-S4b, which meant an AI quality gate could decide
on its own to perform an irreversible external action.  This node splits them:
after the AI gate, the run stops and waits for an explicit human yes.

The gate is skippable, but only by an *explicit* prior statement, never by the
absence of one (see :func:`publish_needs_confirmation`).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from langgraph.store.base import BaseStore
from langgraph.types import interrupt

from backend.agents.nodes._base import NodeResult, _check_cancelled
from backend.services.obligations import (
    build_publish_ledger,
    obligation_ledger_enabled,
    obligation_preview,
)
from backend.services.streaming_memory import scan_pulse_memory
from backend.state.enums import WorkflowPhase
from backend.state.events import ACTION_PUBLISH_REFUSED
from backend.state.schema import XHSGrowthState

logger = logging.getLogger("xhs_growth.graph.nodes")

#: The only two decisions this gate accepts.  Anything else — a missing key, a
#: client that predates the endpoint, a typo — is read as a refusal.  A
#: confirmation gate that treats an unrecognised value as "go ahead" turns
#: every version skew into an unconfirmed publish, which is the exact failure
#: this node exists to prevent.
PUBLISH_CONFIRMED = "confirmed"
PUBLISH_CANCELLED = "cancelled"

#: The ``source`` stamped on the confirmation record, mirroring
#: ``human_feedback.source`` at review_gate (which uses "auto_low_risk").
SOURCE_HUMAN = "human"
SOURCE_AUTO_PUBLISH = "auto_publish"
SOURCE_DRY_RUN = "dry_run"
#: Ledger #62: the pre-publish interlock check refused before anyone was asked.
SOURCE_PREFLIGHT = "interlock_preflight"

#: Why a publish was refused, as recorded in the audit event.  Two distinct
#: facts, because someone diagnosing "why is nothing being posted?" needs to
#: tell a human's "not this one" (working as designed) from a client speaking a
#: dialect this gate does not know (a bug to chase).
REFUSAL_HUMAN = "human_refusal"
REFUSAL_UNRECOGNISED = "unrecognised_decision"
#: The interlock preflight (ledger #62) found an unsatisfied coupling or
#: realization edge, so the publish never reached a human at all.
REFUSAL_INTERLOCK = "interlock_incomplete"
#: Ledger #55: the JevAct decision gate answered a blocking question (privacy
#: leak / compliance block / unfinished placeholder) before anyone was asked.
SOURCE_JEV_GATE = "jev_gate"
REFUSAL_JEV = "jev_gate_blocked"
#: Ledger #61: an unattended publish was refused because every variant repeated
#: a price/policy claim that no source material supports.
SOURCE_CLAIM_AUDIT = "claim_audit"
REFUSAL_CLAIMS = "claim_challenge_unresolved"
#: Ledger #38: a note would collide with another matrix account's recent post.
SOURCE_MATRIX_COLLISION = "matrix_collision_guard"
REFUSAL_MATRIX = "matrix_collision"
#: Ledger #62: the note references carousel images that do not exist.
SOURCE_COMPLETION = "completion_audit"
REFUSAL_COMPLETION = "completion_incomplete"


def publish_needs_confirmation(state: XHSGrowthState | dict[str, Any]) -> bool:
    """Does this run need a fresh human yes before it may publish?

    Two things make the confirmation unnecessary, and each is an explicit
    statement someone already made:

    * ``auto_publish`` — the flag ``POST /start`` and ``POST /api/review/submit``
      have advertised as "审核通过后自动发布" since before this slice, and which
      nothing ever read.  It arrives from either place (workflow level, or the
      approve decision's ``publish_options``); the two are OR-ed, because a
      standing authorisation given in one place is not revoked by omission in
      the other.  Honouring it is what makes this gate a change to the default
      path only — a workflow that already asked not to be asked again still
      publishes straight through.
    * a dry run (:func:`publish_is_dry_run`) — nothing leaves the machine, so
      there is no irreversible act to authorise.

    Everything else — including every unknown/missing value — needs the yes.
    """
    from backend.agents.publisher import publish_is_dry_run

    options = state.get("publish_options") or {}
    if options.get("auto_publish") is True or state.get("auto_publish") is True:
        return False
    return not publish_is_dry_run(state)


def _skip_reason(state: XHSGrowthState | dict[str, Any]) -> str:
    """Which standing authorisation let this run through (for the record)."""
    options = state.get("publish_options") or {}
    if options.get("auto_publish") is True or state.get("auto_publish") is True:
        return SOURCE_AUTO_PUBLISH
    return SOURCE_DRY_RUN


def _account_id(state: XHSGrowthState | dict[str, Any]) -> str:
    """The account this run would publish as.

    One rule, two readers: the interrupt shows it to the human being asked, and
    the audit event records it.  Resolving it twice would let the prompt and the
    record diverge about whose account the decision was about.
    """
    options = state.get("publish_options") or {}
    return str(options.get("account_id") or state.get("account_id", ""))


def _receipt_fields(
    state: XHSGrowthState | dict[str, Any],
    *,
    source: str,
    decision: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Publish receipt: confirmer + source + timestamp (+ optional disclosure)."""
    decision = decision or {}
    options = state.get("publish_options") or {}
    confirmer = (
        decision.get("confirmed_by")
        or decision.get("confirmer")
        or options.get("confirmed_by")
        or options.get("confirmer")
        or state.get("confirmed_by")
        or ("system" if source != SOURCE_HUMAN else "human")
    )
    receipt: dict[str, Any] = {
        "confirmer": str(confirmer),
        "source": source,
        "confirmed_at": datetime.now(UTC).isoformat(),
    }
    disclosure = decision.get("disclosure_confirmed")
    if disclosure is None:
        disclosure = options.get("disclosure_confirmed")
    if disclosure is not None:
        receipt["disclosure_confirmed"] = bool(disclosure)
    # P1-4: AI content declaration — default True when absent (UI defaults ON).
    ai_declared = decision.get("ai_content_declared")
    if ai_declared is None:
        ai_declared = options.get("ai_content_declared")
    if ai_declared is None:
        ai_declared = state.get("ai_content_declared")
    receipt["ai_content_declared"] = True if ai_declared is None else bool(ai_declared)
    return receipt


def _commercial_requires_disclosure(state: XHSGrowthState | dict[str, Any]) -> bool:
    from backend.services.compliance_policy import state_is_commercial

    return state_is_commercial(dict(state))


def _obligation_fields(
    state: XHSGrowthState | dict[str, Any],
    *,
    commercial: bool,
    receipt: dict[str, Any],
) -> dict[str, Any]:
    """Write down what this approved publish still owes (ledger #116).

    Created at approval time, not later: once the note is out, "remember to pin
    a comment" is exactly the kind of task an agent talks itself out of.  A dry
    run owes nothing, and the opt-in switch keeps the confirmation shape
    untouched on every other deployment.
    """
    if not obligation_ledger_enabled():
        return {}
    from backend.agents.publisher import publish_is_dry_run

    if publish_is_dry_run(state):
        return {}
    ledger = build_publish_ledger(
        thread_id=str(state.get("thread_id") or state.get("session_id") or ""),
        account_id=_account_id(state),
        commercial=commercial,
        created_at=receipt.get("confirmed_at"),
    )
    return {"pending_obligations": ledger} if ledger.get("items") else {}


async def _record_refusal(
    state: XHSGrowthState,
    raw: Any,
    *,
    reason: str | None = None,
) -> None:
    """Store one ``kind:"action"`` event for a publish this gate refused.

    The refusal used to be durable only as workflow state — ``phase=CANCELLED``
    plus the confirmation record — which answers "what happened to this thread"
    but not "how often do we refuse, and why".  The Event store is where the
    rest of the run's timeline lives (``node`` / ``llm`` / ``human_wait`` /
    ``tool``), so the refusal goes there too.

    The human's ``comments`` is deliberately **not** included.  It is free text
    from a creator, and the telemetry rule is the Gateway's: an event says what
    happened, the bodies belong behind an explicit, sanitised export.  Nothing
    is lost — the comment still rides ``publish_confirmation`` in state.

    ``reason`` overrides the decision-derived default for refusals that never
    were a decision (the interlock preflight), so an operator can tell "the
    human said no" from "the run was incomplete".

    Best-effort by contract: ``emit_events`` swallows storage failures, so a
    refusal still refuses when telemetry is down.
    """
    from backend.state.events import action_perf_entry, emit_events, resolve_thread_id

    resolved = reason or (REFUSAL_HUMAN if raw == PUBLISH_CANCELLED else REFUSAL_UNRECOGNISED)
    await emit_events(
        resolve_thread_id(state),
        [
            action_perf_entry(
                ACTION_PUBLISH_REFUSED,
                account_id=_account_id(state),
                gate="publish",
                reason=resolved,
            )
        ],
    )


async def publish_gate_node(state: XHSGrowthState, *, store: BaseStore) -> dict[str, Any]:
    """Stop before the irreversible publish and wait for a human decision.

    Flow:
    1. A standing authorisation is already in state (auto_publish, or a dry
       run) → no interrupt; record the confirmation with its source and keep
       phase=PUBLISHING so ``publish_gate_outcome`` routes to the publisher.
    2. Otherwise ``interrupt()`` with ``gate="publish"`` — the same dynamic
       interrupt pattern as review_gate / ripple_gate, which is what makes
       ``Command(resume=...)`` the resuming channel (an ``interrupt_before``
       entry could not be resumed that way, and would also need a second
       entry point in the compiled graph).

    Decision format (from ``Command(resume=decision)``):
      {"decision": "confirmed"} → PUBLISHING → publisher
      {"decision": "cancelled"} → CANCELLED  → END (nothing is published)

    A refusal sets ``phase=CANCELLED``, not ``ERROR``: a human saying "not this
    one" is a decision, not a fault.  Leaving the phase at PUBLISHING was the
    other candidate and is worse — with the publisher skipped, the run would
    have no next nodes and ``derive_status`` would report *completed* for a
    note that was never posted.
    """
    _check_cancelled(state)

    # Ledger #62 (opt-in): refuse *before* asking anyone.  A note whose body
    # promises a card that was never drawn is incomplete, and making a human
    # spot that by eye is exactly the failure the typed completion graph
    # exists to remove.  Switched off = no state reads, no new keys.
    from backend.services.publish_preflight import issue_summary, run_preflight

    preflight = run_preflight(state)
    preflight_fields: dict[str, Any] = (
        {"publish_preflight": preflight.as_dict()} if preflight.checked else {}
    )
    if preflight.blocked:
        logger.warning(
            "publish gate: interlock preflight refused the publish (%d issue(s))",
            len(preflight.issues),
        )
        await _record_refusal(state, PUBLISH_CANCELLED, reason=REFUSAL_INTERLOCK)
        return NodeResult(
            {
                "publish_confirmation": {
                    "decision": PUBLISH_CANCELLED,
                    "source": SOURCE_PREFLIGHT,
                    **_receipt_fields(state, source=SOURCE_PREFLIGHT),
                    "error_code": REFUSAL_INTERLOCK,
                    "comments": issue_summary(preflight.issues),
                },
                **preflight_fields,
                "phase": WorkflowPhase.CANCELLED,
                "is_blocking": True,
            },
            "publish_gate",
        ).to_dict()

    # Ledger #55 (opt-in): answer the fixed publish questions from state before
    # asking anyone. A privacy leak, a compliance-blocking verdict or an
    # unfinished placeholder refuses here; the report rides state and the human
    # payload so the operator sees which questions were answered.
    from backend.services.jev_gate import evaluate_publish_gate

    jev = evaluate_publish_gate(state)
    jev_fields: dict[str, Any] = {"publish_jev": jev.as_dict()} if jev.checked else {}
    if jev.blocked:
        logger.warning(
            "publish gate: JevAct gate refused the publish (%s)",
            "; ".join(jev.reasons),
        )
        await _record_refusal(state, PUBLISH_CANCELLED, reason=REFUSAL_JEV)
        return NodeResult(
            {
                "publish_confirmation": {
                    "decision": PUBLISH_CANCELLED,
                    "source": SOURCE_JEV_GATE,
                    **_receipt_fields(state, source=SOURCE_JEV_GATE),
                    "error_code": REFUSAL_JEV,
                    "comments": "; ".join(jev.reasons),
                },
                **preflight_fields,
                **jev_fields,
                "phase": WorkflowPhase.CANCELLED,
                "is_blocking": True,
            },
            "publish_gate",
        ).to_dict()

    # Ledger #61 (opt-in): every variant agreeing on a price/policy claim is not
    # evidence for it.  A human confirmation resolves the challenge (the report
    # rides the payload); an unattended real publish has nobody to resolve it,
    # so it is refused.  A dry run leaves nothing behind and is never refused.
    from backend.services.claim_audit import evaluate_variant_claims

    claims = evaluate_variant_claims(state)
    claim_fields: dict[str, Any] = {"claim_audit": claims.as_dict()} if claims.checked else {}
    if claims.checked and claims.blocked and not publish_needs_confirmation(state):
        from backend.agents.publisher import publish_is_dry_run

        if not publish_is_dry_run(state):
            logger.warning(
                "publish gate: consensus claims have no evidence (%s)",
                ", ".join(claims.unverified_claims),
            )
            await _record_refusal(state, PUBLISH_CANCELLED, reason=REFUSAL_CLAIMS)
            return NodeResult(
                {
                    "publish_confirmation": {
                        "decision": PUBLISH_CANCELLED,
                        "source": SOURCE_CLAIM_AUDIT,
                        **_receipt_fields(state, source=SOURCE_CLAIM_AUDIT),
                        "error_code": REFUSAL_CLAIMS,
                        "comments": "未证实的价格/政策断言: " + ", ".join(claims.unverified_claims),
                    },
                    **preflight_fields,
                    **jev_fields,
                    **claim_fields,
                    "phase": WorkflowPhase.CANCELLED,
                    "is_blocking": True,
                },
                "publish_gate",
            ).to_dict()

    # Ledger #38 (opt-in): a note that matches another matrix account's recent
    # post looks coordinated to the platform.  Content/template collisions are
    # refused for every path — confirming cannot make two accounts' notes
    # different.  Schedule-only findings are reported but not blocking.
    from backend.services.collision_guard import evaluate_matrix_collisions

    collisions = await evaluate_matrix_collisions(state, store)
    collision_fields: dict[str, Any] = (
        {"matrix_collision": collisions.as_dict()} if collisions.checked else {}
    )
    if collisions.blocked:
        detail = "; ".join(
            f"{finding.other_account_id}:{'+'.join(finding.reasons)}"
            for finding in collisions.blocking_findings
        )
        logger.warning("publish gate: matrix collision refused the publish (%s)", detail)
        await _record_refusal(state, PUBLISH_CANCELLED, reason=REFUSAL_MATRIX)
        return NodeResult(
            {
                "publish_confirmation": {
                    "decision": PUBLISH_CANCELLED,
                    "source": SOURCE_MATRIX_COLLISION,
                    **_receipt_fields(state, source=SOURCE_MATRIX_COLLISION),
                    "error_code": REFUSAL_MATRIX,
                    "comments": f"与其他账号内容撞题: {detail}",
                },
                **preflight_fields,
                **jev_fields,
                **claim_fields,
                **collision_fields,
                "phase": WorkflowPhase.CANCELLED,
                "is_blocking": True,
            },
            "publish_gate",
        ).to_dict()

    # Ledger #62 (opt-in): copy that references image N or "swipe left" needs a
    # carousel that can realise it.  Coupling defects are objective, so an
    # unattended real publish is refused; a dry run only reports.
    from backend.services.completion_audit import evaluate_completion

    completion = evaluate_completion(state)
    completion_fields: dict[str, Any] = (
        {"completion_audit": completion.as_dict()} if completion.checked else {}
    )
    if completion.blocked:
        from backend.agents.publisher import publish_is_dry_run

        if not publish_is_dry_run(state):
            detail = "; ".join(
                f"{issue.source}->{issue.target}:{issue.reason}"
                for issue in completion.blocking_issues
            )
            logger.warning("publish gate: completion audit refused the publish (%s)", detail)
            await _record_refusal(state, PUBLISH_CANCELLED, reason=REFUSAL_COMPLETION)
            return NodeResult(
                {
                    "publish_confirmation": {
                        "decision": PUBLISH_CANCELLED,
                        "source": SOURCE_COMPLETION,
                        **_receipt_fields(state, source=SOURCE_COMPLETION),
                        "error_code": REFUSAL_COMPLETION,
                        "comments": f"文案与视觉计划不完整: {detail}",
                    },
                    **preflight_fields,
                    **jev_fields,
                    **claim_fields,
                    **completion_fields,
                    "phase": WorkflowPhase.CANCELLED,
                    "is_blocking": True,
                },
                "publish_gate",
            ).to_dict()

    # Ledger upper-layer read-only plan: standard vs long-article pagination.
    from backend.services.long_article import evaluate_long_article

    long_article = evaluate_long_article(state)
    long_article_fields: dict[str, Any] = (
        {"long_article_plan": long_article.as_dict()} if long_article.checked else {}
    )

    # Both the auto path and the human path need these two facts; resolving
    # them once keeps the disclosure decision and the obligation ledger from
    # disagreeing about whether this is a commercial note.
    copy = state.get("copy_content") or {}
    needs_disclosure = _commercial_requires_disclosure(state)

    if not publish_needs_confirmation(state):
        reason = _skip_reason(state)
        # Commercial / brief runs still need disclosure even on auto_publish.
        if needs_disclosure:
            from backend.services.compliance_policy import commercial_disclosure_ok

            # Standing auto_publish cannot bypass disclosure for 商单.
            probe = {
                **dict(state),
                "publish_confirmation": {
                    **(state.get("publish_confirmation") or {}),
                    "disclosure_confirmed": (
                        (state.get("publish_options") or {}).get("disclosure_confirmed") is True
                        or state.get("disclosure_confirmed") is True
                    ),
                },
            }
            if not commercial_disclosure_ok(probe):
                logger.warning(
                    "publish gate: commercial run missing disclosure — refusing auto path"
                )
                return NodeResult(
                    {
                        "publish_confirmation": {
                            "decision": PUBLISH_CANCELLED,
                            "source": reason,
                            **_receipt_fields(state, source=reason),
                            "error_code": "commercial_disclosure_required",
                            "comments": "商单缺少合作披露勾选或文案标注",
                        },
                        "phase": WorkflowPhase.CANCELLED,
                        "is_blocking": True,
                    },
                    "publish_gate",
                ).to_dict()
        logger.info("publish gate: standing authorisation present (%s), not interrupting", reason)
        receipt = _receipt_fields(state, source=reason)
        obligations = _obligation_fields(state, commercial=needs_disclosure, receipt=receipt)
        pulse = await scan_pulse_memory(state, store)
        pulse_fields = {"memory_interventions": pulse} if pulse.get("interventions") else {}
        return NodeResult(
            {
                "publish_confirmation": {
                    "decision": PUBLISH_CONFIRMED,
                    **receipt,
                    **obligations,
                    **pulse_fields,
                },
                **preflight_fields,
                **jev_fields,
                **claim_fields,
                **collision_fields,
                **completion_fields,
                **long_article_fields,
                "phase": WorkflowPhase.PUBLISHING,
            },
            "publish_gate",
        ).to_dict()

    # ``gate="publish"`` is the contract with derive_status: an interrupt whose
    # payload carries it derives AWAITING_PUBLISH rather than falling through to
    # a generic awaiting state.
    publish_summary: dict[str, Any] = {
        "title": (copy.get("selected_title") or ""),
        "has_images": bool((state.get("visual_plan") or {}).get("image_paths")),
        "account_id": _account_id(state),
        "is_commercial": needs_disclosure,
        "requires_disclosure": needs_disclosure,
    }
    if preflight.checked:
        publish_summary["interlock"] = preflight.as_dict()
    if jev.checked:
        publish_summary["jev"] = jev.as_dict()
    if claims.checked:
        publish_summary["claims"] = claims.as_dict()
    if collisions.checked:
        publish_summary["collisions"] = collisions.as_dict()
    if completion.checked:
        publish_summary["completion"] = completion.as_dict()
    if long_article.checked:
        publish_summary["long_article"] = long_article.as_dict()
    if obligation_ledger_enabled():
        publish_summary["obligations_preview"] = obligation_preview(commercial=needs_disclosure)
    pulse = await scan_pulse_memory(state, store)
    if pulse.get("interventions"):
        publish_summary["memory_interventions"] = pulse
    decision = interrupt({"gate": "publish", "publish_summary": publish_summary})

    raw: Any = PUBLISH_CANCELLED
    comments = ""
    decision_dict: dict[str, Any] = {}
    if isinstance(decision, dict):
        decision_dict = decision
        raw = decision.get("decision", PUBLISH_CANCELLED)
        comments = str(decision.get("comments") or "")

    confirmed = raw == PUBLISH_CONFIRMED
    if confirmed and needs_disclosure:
        from backend.services.compliance_policy import commercial_disclosure_ok

        probe = {
            **dict(state),
            "publish_confirmation": {
                **decision_dict,
                "disclosure_confirmed": decision_dict.get("disclosure_confirmed") is True,
            },
        }
        if not commercial_disclosure_ok(probe):
            logger.warning("publish gate: commercial disclosure missing — refusing")
            confirmed = False
            comments = comments or "商单发布前须勾选已报备/已标注，且文案保留合作标注"
            decision_dict = {**decision_dict, "error_code": "commercial_disclosure_required"}

    if not confirmed and raw != PUBLISH_CANCELLED and "error_code" not in decision_dict:
        # Not silence: an unrecognised value is worth a line, because it means a
        # caller is speaking a dialect this gate does not know.
        logger.warning("publish gate: unrecognised decision %r — refusing the publish", raw)

    logger.info("publish gate: %s", "confirmed" if confirmed else "cancelled")

    if not confirmed:
        await _record_refusal(state, raw)

    receipt = _receipt_fields(state, source=SOURCE_HUMAN, decision=decision_dict)
    obligations = (
        _obligation_fields(state, commercial=needs_disclosure, receipt=receipt) if confirmed else {}
    )
    return NodeResult(
        {
            "publish_confirmation": {
                "decision": PUBLISH_CONFIRMED if confirmed else PUBLISH_CANCELLED,
                "comments": comments,
                **receipt,
                **obligations,
                **(
                    {"error_code": decision_dict["error_code"]}
                    if decision_dict.get("error_code")
                    else {}
                ),
            },
            **preflight_fields,
            **jev_fields,
            **claim_fields,
            **collision_fields,
            **completion_fields,
            **long_article_fields,
            "phase": WorkflowPhase.PUBLISHING if confirmed else WorkflowPhase.CANCELLED,
        },
        "publish_gate",
    ).to_dict()
