"""Context Compiler pipeline (P1b-S1 skeleton; S2/S3 wired the recall and the
segmented prompt YAML, P1c-S4 feeds the L1 tool-schema layer).

The stages are pure, deterministic functions (info.md D6': no LLM rerank).
``compile_prompt`` is the entry point agents use: it parses the (segmented)
prompt YAML and delegates the dedup / rerank / budget / ordering work below.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

from backend.context.estimator import estimate_tokens
from backend.context.models import (
    LAYER_ORDER,
    CompiledPrompt,
    ContextItem,
    PromptLayer,
    RetrievalResult,
    RunContext,
    TrustClass,
)
from backend.context.segments import parse_system_segments
from backend.harness.runtime import get_policy

# Budget trimming pulls from the tail of the stability order (L5 first, then
# L4); L0-L3 are static context and are never trimmed (info.md D4').
_TRIM_ORDER: tuple[PromptLayer, ...] = (
    PromptLayer.L5_OBSERVATION,
    PromptLayer.L4_MEMORY,
)

# Closed trust multipliers for deterministic rerank (票 5ad / P1-A follow-up).
# Relative order is load-bearing; values are measurable constants, not learned.
TRUST_RERANK_WEIGHTS: Mapping[TrustClass, float] = {
    TrustClass.INTERNAL_FACT: 1.0,
    TrustClass.MEMORY: 0.85,
    TrustClass.MODEL_GENERATED: 0.7,
    TrustClass.EXTERNAL_DOCUMENT: 0.55,
    TrustClass.UNSPECIFIED: 0.5,
}


def dedup_items(items: tuple[ContextItem, ...]) -> tuple[ContextItem, ...]:
    """Order-stable dedup by ``(source, body)`` — first occurrence wins."""
    seen: set[tuple[str, str]] = set()
    unique: list[ContextItem] = []
    for item in items:
        key = (item.source, item.body)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return tuple(unique)


def _recency_key(item: ContextItem) -> tuple[int, float]:
    """Sort key for recency, ascending = newest first, ``None`` last.

    Timestamped items get ``(0, -epoch)`` so newer (larger epoch → more
    negative key) sorts first; ``None`` timestamps get ``(1, 0.0)`` and sort
    last (oldest).  Epoch conversion keeps the key a plain float; naive
    datetimes resolve against the local timezone, which is fine for ordering
    purposes and keeps the sort total.
    """
    if item.timestamp is None:
        return (1, 0.0)
    return (0, -item.timestamp.timestamp())


def _trust_weight(item: ContextItem) -> float:
    """Lookup :data:`TRUST_RERANK_WEIGHTS`; missing/unknown → ``UNSPECIFIED``."""
    return TRUST_RERANK_WEIGHTS.get(item.trust_class, TRUST_RERANK_WEIGHTS[TrustClass.UNSPECIFIED])


def rerank_items(
    items: tuple[ContextItem, ...],
    source_weights: Mapping[str, float] | None = None,
) -> tuple[ContextItem, ...]:
    """Deterministic rerank (info.md D6').

    Order: ``priority`` desc, then effective confidence
    (``confidence * source_weight * trust_weight``) desc, then recency desc.
    ``trust_weight`` always applies from :data:`TRUST_RERANK_WEIGHTS`
    (``verified`` / TTL are not factors). The sort is stable, so equal keys
    keep recall order.
    """
    weights = source_weights or {}

    def key(item: ContextItem) -> tuple[int, float, tuple[int, float]]:
        effective = item.confidence * weights.get(item.source, 1.0) * _trust_weight(item)
        return (-item.priority, -effective, _recency_key(item))

    return tuple(sorted(items, key=key))


_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9]+")
_DEFAULT_OVERLAP_PENALTY = 0.15


def _overlap_penalty() -> float:
    """Resolve the marginal-utility overlap penalty from the environment.

    ``XHS_CONTEXT_OVERLAP_PENALTY`` is a bounded knob: 0 restores the legacy
    "drop the tail" budget exactly; values above 0.9 would starve every item
    that shares a topic with a higher layer, so the resolver clamps.
    """
    raw = os.environ.get("XHS_CONTEXT_OVERLAP_PENALTY", "")
    if not raw:
        return _DEFAULT_OVERLAP_PENALTY
    try:
        value = float(raw)
    except ValueError:
        return _DEFAULT_OVERLAP_PENALTY
    return max(0.0, min(0.9, value))


def _token_set(body: str) -> set[str]:
    return set(_TOKEN_RE.findall((body or "").lower()))


def token_overlap_ratio(body: str, selected: set[str]) -> float:
    """Fraction of ``body`` tokens already present in the selected context."""
    tokens = _token_set(body)
    if not tokens:
        return 0.0
    return len(tokens & selected) / len(tokens)


def marginal_utility(
    item: ContextItem,
    selected_tokens: set[str],
    *,
    overlap_penalty: float = _DEFAULT_OVERLAP_PENALTY,
) -> float:
    """``cost_i × (1 − penalty × overlap_i)`` — the budget's utility proxy.

    This is the practical form of MemCredit's ``Δ̂_i / d_i(S)``: an item that
    only restates tokens already selected contributes almost nothing to the
    prompt and should be dropped before a genuinely new item.
    """
    cost = max(1, estimate_tokens(item.body))
    overlap = token_overlap_ratio(item.body, selected_tokens)
    return cost * max(0.05, 1.0 - max(0.0, min(0.9, overlap_penalty)) * overlap)


def apply_item_budget(
    items_by_layer: Mapping[PromptLayer, tuple[ContextItem, ...]],
    budget: int,
    *,
    reserved: int = 0,
    overlap_penalty: float | None = None,
) -> dict[PromptLayer, tuple[ContextItem, ...]]:
    """Trim item layers under ``budget`` with a marginal-utility penalty.

    The legacy contract is preserved: L5 is trimmed before L4 and static
    layers are never touched.  With ``overlap_penalty=0`` the victim is
    always the tail item (lowest priority/confidence/recency).  With the
    default penalty, the victim is the item with the lowest marginal utility
    against everything else already selected — a near-duplicate gets dropped
    before a novel, longer item even if it sits earlier in the rerank order.
    """
    penalty = _overlap_penalty() if overlap_penalty is None else max(0.0, min(0.9, overlap_penalty))

    def total(mapping: Mapping[PromptLayer, tuple[ContextItem, ...]]) -> int:
        return sum(estimate_tokens(item.body) for items in mapping.values() for item in items)

    trimmed = {layer: items for layer, items in items_by_layer.items()}
    for layer in _TRIM_ORDER:
        while total(trimmed) + reserved > budget and trimmed.get(layer):
            current = trimmed[layer]
            if penalty <= 0 or len(current) == 1:
                trimmed[layer] = current[:-1]
                continue
            # Selected tokens from every *other* kept item: non-trim layers,
            # earlier trim layers, and the rest of this layer.
            other_bodies = [item.body for other_layer, items in trimmed.items() for item in items]
            selected_tokens: set[str] = set()
            for body in other_bodies:
                selected_tokens |= _token_set(body)
            # Score each candidate against all *other* items.  Ties break
            # toward the tail so legacy ordering remains the default.
            victim = min(
                range(len(current)),
                key=lambda idx: (
                    marginal_utility(
                        current[idx],
                        _tokens_without(other_bodies, current[idx].body),
                        overlap_penalty=penalty,
                    ),
                    -idx,
                ),
            )
            trimmed[layer] = current[:victim] + current[victim + 1 :]
    return trimmed


def _tokens_without(bodies: list[str], exclude_body: str) -> set[str]:
    """Token union of ``bodies`` minus one occurrence of ``exclude_body``."""
    selected: set[str] = set()
    skipped = False
    for body in bodies:
        if not skipped and body == exclude_body:
            skipped = True
            continue
        selected |= _token_set(body)
    return selected


class ContextCompiler:
    """Assembles the final layered prompt (S1 skeleton: pure assembly).

    The caller supplies the static layer texts (L0-L3 until S3 introduces the
    segmented prompt YAML) and the recall outcomes; the compiler dedups and
    reranks the item layers, applies the optional token budget (L5→L4), and
    renders everything in canonical L0→L5 order.
    """

    def compile(
        self,
        run_context: RunContext,
        sections: Mapping[PromptLayer, str],
        retrievals: tuple[RetrievalResult, ...] = (),
        *,
        budget: int | None = None,
        source_weights: Mapping[str, float] | None = None,
        annotate_provenance: bool = False,
    ) -> CompiledPrompt:
        """Compile static sections + recall items into a layered prompt.

        ``run_context`` supplies the L1 section (``tool_schema``): the layer is
        the one static layer the prompt YAML cannot carry, because it is
        *rendered* from the capability registry rather than written by hand.
        Seeding it here rather than at each call site keeps "where does L1 go?"
        a single decision — the LAYER_ORDER rendering below already places it
        between L0 and L2, and the trim order below never touches it.

        ``annotate_provenance`` appends :meth:`ContextItem.provenance_label`
        to every recalled body. Off by default **on purpose**: the P1b
        baseline pins rendered bytes, so turning the tag on is an explicit
        migration (refresh the snapshot in the same change), not a silent
        prompt drift.
        """
        if run_context.tool_schema:
            seeded = dict(sections)
            existing = seeded.get(PromptLayer.L1_TOOL_SCHEMA, "")
            seeded[PromptLayer.L1_TOOL_SCHEMA] = "\n".join(
                part for part in (existing, run_context.tool_schema) if part
            )
            sections = seeded
        items_by_layer: dict[PromptLayer, list[ContextItem]] = {}
        for result in retrievals:
            items_by_layer.setdefault(result.layer, []).extend(
                item for item in result.items if item.is_temporally_active()
            )
        merged = {
            layer: rerank_items(dedup_items(tuple(items)), source_weights)
            for layer, items in items_by_layer.items()
        }
        trimmed = False
        if budget is not None:
            reserved = sum(estimate_tokens(text) for text in sections.values())
            before = sum(len(items) for items in merged.values())
            merged = apply_item_budget(merged, budget, reserved=reserved)
            trimmed = sum(len(items) for items in merged.values()) < before

        layers: dict[PromptLayer, str] = {}
        total = 0
        for layer in LAYER_ORDER:
            section = sections.get(layer, "")
            bodies = [_render_item(item, annotate_provenance) for item in merged.get(layer, ())]
            text = "\n".join(part for part in (section, *bodies) if part)
            if text:
                layers[layer] = text
                total += estimate_tokens(text)
        if trimmed:
            from backend.services.active_rules import (
                extract_active_rules,
                format_rule_reanchor,
                rule_reanchor_enabled,
            )

            if rule_reanchor_enabled():
                block = format_rule_reanchor(
                    extract_active_rules(sections.get(PromptLayer.L0_SYSTEM, ""))
                )
                if block:
                    target = next(
                        (
                            layer
                            for layer in (
                                PromptLayer.L5_OBSERVATION,
                                PromptLayer.L4_MEMORY,
                                PromptLayer.L3_TASK,
                            )
                            if layers.get(layer)
                        ),
                        PromptLayer.L3_TASK,
                    )
                    layers[target] = "\n\n".join(
                        part for part in (layers.get(target, ""), block) if part
                    )
                    total += estimate_tokens(block)
        return CompiledPrompt(layers=layers, total_token_cost=total)

    def compile_prompt(
        self,
        run_context: RunContext,
        system_text: str,
        user_template: str = "",
        retrievals: tuple[RetrievalResult, ...] = (),
        *,
        budget: int | None = None,
        source_weights: Mapping[str, float] | None = None,
        annotate_provenance: bool = False,
    ) -> CompiledPrompt:
        """Compile a (segmented) prompt YAML pair into a layered prompt.

        S3 entry point: ``system_text`` is parsed by the segment schema
        (markers -> L0-L5; no markers -> single L0, so unsegmented YAML keeps
        compiling byte-identically), and ``user_template`` becomes the L3
        task layer (appended to any L3 segment the system text carries).
        Everything else — dedup, rerank, budget (L5 first), rendering — is
        the S1 :meth:`compile` path.
        """
        sections = parse_system_segments(system_text)
        if user_template:
            existing = sections.get(PromptLayer.L3_TASK, "")
            sections[PromptLayer.L3_TASK] = "\n\n".join(
                part for part in (existing, user_template) if part
            )
        if budget is None:
            # An explicit budget (a caller that already knows its limit) always
            # wins; only the unset case asks the policy.  The default policy
            # returns None, so today's no-trimming output is unchanged.
            budget = get_policy().context_budget(phase=run_context.phase)
            if budget is None:
                from backend.services.mosaic_budget import (
                    mosaic_budget_enabled,
                    phase_memory_budget,
                )

                if mosaic_budget_enabled():
                    reserved = sum(estimate_tokens(text) for text in sections.values())
                    if run_context.tool_schema:
                        reserved += estimate_tokens(run_context.tool_schema)
                    budget = reserved + phase_memory_budget(run_context.phase)
        return self.compile(
            run_context,
            sections,
            retrievals,
            budget=budget,
            source_weights=source_weights,
            annotate_provenance=annotate_provenance,
        )


def _render_item(item: ContextItem, annotate: bool) -> str:
    """One recalled body, optionally followed by its provenance tag."""
    if not annotate:
        return item.body
    return f"{item.body}  {item.provenance_label()}"
