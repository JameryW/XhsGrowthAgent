"""JevAct single-pass decision gate — production seam (ledger #55).

The deterministic contract lives in
:func:`backend.services.decision_contracts.jev_decision_gate`.  It can already
aggregate code checks, a hand-off checklist and calibrated yes/no log
probabilities; this module is its production caller.

Two boundaries are gated:

``publish``
    Before the publish gate asks a human (or lets an ``auto_publish`` run
    through), the fixed publish question set is answered from evidence already
    in workflow state: privacy leaks, a compliance-blocking verdict and
    unfinished placeholders.  A violation refuses the publish before anyone is
    asked, and the report rides the interrupt payload so the operator sees the
    answered questions instead of a bare refusal.

``hand-off``
    Before a DM is sent as the hand-off of a qualification conversation, the
    five-slot checklist (date / duration / item tier / budget / pickup region)
    and the outbound safety questions (external contact, external link,
    unverified price, unauthorized commitment) must pass.

Answers are deterministic.  Deterministic evidence is encoded as confident
finite log probabilities (``0`` / ``-20``) rather than invented probabilities;
questions that cannot be settled locally stay unknown, and unknown questions
never block by themselves (the contract's rule).  A caller that supplies real
``jev_logprobs`` (a single-forward probe) overrides the local answer for the
same question id — the probability path stays reachable without pretending the
gate has a probe it does not have.

Opt-in: ``XHS_JEV_GATE`` unset means :func:`evaluate_publish_gate` /
:func:`evaluate_dm_handoff` return an unchecked report without reading state, so
the default paths stay byte-identical (no new keys, no new refusal).
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from backend.services.decision_contracts import (
    ChecklistItem,
    DecisionGateReport,
    PolicyQuestion,
    QuestionLogprob,
    jev_decision_gate,
)

logger = logging.getLogger("xhs_growth.services.jev_gate")

__all__ = [
    "HANDOFF_QUESTIONS",
    "JEV_GATE_ENV",
    "JevGateReport",
    "PUBLISH_QUESTIONS",
    "evaluate_dm_handoff",
    "evaluate_publish_gate",
    "jev_gate_enabled",
]

#: Opt-in switch for both production seams.  Unset/empty = not run at all.
JEV_GATE_ENV = "XHS_JEV_GATE"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
#: A deterministic local answer is certain, but still a finite log probability
#: so the contract's softmax treats it as known.  ``0`` vs ``-20`` yields
#: P(yes) ~= 1 or ~= 0; both sides stay finite (the contract marks non-finite as
#: unknown, which is reserved for evidence that really is missing).
_CONFIDENT_LOGPROB = 20.0

_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_ID_CARD_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
_CONTACT_RE = re.compile(r"微信|weixin|\bvx\b|v信|加我|手机号|联系电话", re.IGNORECASE)
_PLACEHOLDER_RE = re.compile(r"待补充|待填写|TBD|TODO|\{\{|\}\}|【\s*】", re.IGNORECASE)

PUBLISH_QUESTIONS: tuple[PolicyQuestion, ...] = (
    PolicyQuestion(
        "pii_leak",
        "标题、正文或话题是否包含电话/邮箱/微信/证件号等可直接定位客户的隐私信息？",
    ),
    PolicyQuestion("compliance_blocking", "合规词表是否已把这篇内容判定为阻断？"),
    PolicyQuestion("unfinished_placeholder", "标题或正文是否仍有待补充占位符？"),
)

HANDOFF_QUESTIONS: tuple[PolicyQuestion, ...] = (
    PolicyQuestion("external_contact", "回复是否包含微信/手机号等站外联系方式？"),
    PolicyQuestion("external_link", "回复是否包含站外链接？"),
    PolicyQuestion("unverified_price", "回复是否给出未经核实的报价？"),
    PolicyQuestion("unauthorized_commitment", "回复是否包含库存/最低价等越权承诺？"),
)


@dataclass(frozen=True)
class JevGateReport:
    """One gate outcome, with the contract report retained for audit."""

    gate: str
    checked: bool
    blocked: bool
    reasons: tuple[str, ...] = ()
    report: DecisionGateReport | None = None

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "gate": self.gate,
            "checked": self.checked,
            "blocked": self.blocked,
            "reasons": list(self.reasons),
        }
        if self.report is not None:
            payload["gate_report"] = self.report.as_dict()
        return payload


def jev_gate_enabled() -> bool:
    """Is the JevAct production gate switched on?"""
    return os.environ.get(JEV_GATE_ENV, "").strip().lower() in _TRUTHY


def _local_answer(question_id: str, violated: bool) -> QuestionLogprob:
    """Encode one deterministic violation as a confident yes/no answer."""
    return QuestionLogprob(
        question_id=question_id,
        yes_logprob=0.0 if violated else -_CONFIDENT_LOGPROB,
        no_logprob=-_CONFIDENT_LOGPROB if violated else 0.0,
    )


def _caller_answers(
    raw: Iterable[Any] | None,
) -> dict[str, QuestionLogprob | Mapping[str, Any]]:
    """Index caller-supplied log probabilities by question id (last wins)."""
    indexed: dict[str, QuestionLogprob | Mapping[str, Any]] = {}
    for item in raw or ():
        if isinstance(item, QuestionLogprob):
            indexed[item.question_id] = item
            continue
        if isinstance(item, Mapping):
            question_id = str(item.get("question_id") or item.get("id") or "").strip()
            if question_id:
                indexed[question_id] = item
    return indexed


def _merge_answers(
    questions: Sequence[PolicyQuestion],
    local: Iterable[QuestionLogprob],
    caller: Iterable[Any] | None,
) -> list[QuestionLogprob | Mapping[str, Any]]:
    """Prefer a caller's probe answer, else the local deterministic answer."""
    caller_map = _caller_answers(caller)
    local_map = {item.question_id: item for item in local}
    merged: list[QuestionLogprob | Mapping[str, Any]] = []
    for question in questions:
        supplied = caller_map.get(question.question_id)
        if supplied is not None:
            merged.append(supplied)
        elif question.question_id in local_map:
            merged.append(local_map[question.question_id])
    return merged


def _copy_parts(state: Mapping[str, Any]) -> tuple[str, str, str]:
    """Return title, body, and the privacy-scan blob for the final copy."""
    copy = state.get("copy_content") or {}
    if not isinstance(copy, Mapping):
        copy = {}
    title = str(copy.get("selected_title") or copy.get("title") or "").strip()
    body = str(copy.get("body_text") or copy.get("body") or "").strip()
    raw_hashtags = copy.get("hashtags") or ()
    if isinstance(raw_hashtags, str):
        hashtags = raw_hashtags
    elif isinstance(raw_hashtags, Iterable):
        hashtags = " ".join(str(tag) for tag in raw_hashtags)
    else:
        hashtags = ""
    return title, body, f"{title}\n{body}\n{hashtags}".strip()


def _has_pii(blob: str) -> bool:
    return any(pattern.search(blob) for pattern in (_PHONE_RE, _EMAIL_RE, _ID_CARD_RE, _CONTACT_RE))


def _publish_local_answers(state: Mapping[str, Any], blob: str) -> list[QuestionLogprob]:
    from backend.services.compliance_policy import state_is_blocking

    return [
        _local_answer("pii_leak", _has_pii(blob)),
        _local_answer("compliance_blocking", state_is_blocking(dict(state))),
        _local_answer("unfinished_placeholder", bool(_PLACEHOLDER_RE.search(blob))),
    ]


def evaluate_publish_gate(
    state: Mapping[str, Any] | None,
    *,
    logprobs: Iterable[Any] | None = None,
) -> JevGateReport:
    """Answer the fixed publish questions before the human authorisation gate."""
    if not jev_gate_enabled():
        return JevGateReport(gate="publish", checked=False, blocked=False)
    data: Mapping[str, Any] = state if isinstance(state, Mapping) else {}
    title, body, blob = _copy_parts(data)
    local = _publish_local_answers(data, blob)
    supplied = logprobs if logprobs is not None else data.get("jev_logprobs")
    report = jev_decision_gate(
        {
            "account_id": str(data.get("account_id") or "").strip(),
            "title": title,
            "body": body,
        },
        required_fields=("account_id", "title", "body"),
        question_logprobs=_merge_answers(PUBLISH_QUESTIONS, local, supplied),
        policy_questions=PUBLISH_QUESTIONS,
    )
    if report.blocked:
        logger.warning("jev gate: publish refused (%s)", "; ".join(report.reasons))
    return JevGateReport(
        gate="publish",
        checked=True,
        blocked=report.blocked,
        reasons=report.reasons,
        report=report,
    )


def evaluate_dm_handoff(
    *,
    reply: str,
    qualification: Any | None = None,
    known_prices: Sequence[float] | None = None,
    account_id: str = "",
    logprobs: Iterable[Any] | None = None,
) -> JevGateReport:
    """Answer the fixed hand-off questions before a qualification DM is sent.

    ``qualification`` (a ``QualificationFSM`` or its ``to_dict`` shape) is the
    signal that this message *is* a hand-off; without it the slot checklist is
    not required, so an ordinary inbound reply is not forced through the five
    sales slots.  The outbound safety questions are always answered.
    """
    if not jev_gate_enabled():
        return JevGateReport(gate="handoff", checked=False, blocked=False)

    from backend.services.dm_qualification import (
        QUESTION_ORDER,
        QualificationFSM,
        gate_outbound,
    )

    if qualification is None:
        fsm = QualificationFSM()
    elif isinstance(qualification, QualificationFSM):
        fsm = qualification
    else:
        fsm = QualificationFSM.from_dict(dict(qualification))

    prices = tuple(known_prices or ())
    verdict = gate_outbound(fsm, reply or "", known_prices=prices)
    violations = {str(item) for item in verdict.get("violations") or ()}
    local = [
        _local_answer("external_contact", "external_contact" in violations),
        _local_answer("external_link", "external_link" in violations),
        _local_answer("unverified_price", "unverified_price" in violations),
        _local_answer("unauthorized_commitment", "unauthorized_commitment" in violations),
    ]
    required = tuple(slot.value for slot in QUESTION_ORDER)
    checklist = tuple(
        ChecklistItem(
            name=name,
            required=True,
            settled=bool(fsm.slots.get(name)),
        )
        for name in required
    )
    report = jev_decision_gate(
        {"account_id": account_id, "reply": reply or ""},
        required_fields=("reply",),
        question_logprobs=_merge_answers(HANDOFF_QUESTIONS, local, logprobs),
        policy_questions=HANDOFF_QUESTIONS,
        checklist=checklist,
        handoff=qualification is not None,
        handoff_fields=required,
    )
    if report.blocked:
        logger.warning("jev gate: DM hand-off refused (%s)", "; ".join(report.reasons))
    return JevGateReport(
        gate="handoff",
        checked=True,
        blocked=report.blocked,
        reasons=report.reasons,
        report=report,
    )
