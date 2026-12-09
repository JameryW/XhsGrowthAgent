"""Tool Gateway — the single invocation path (P1c-S2).

Everything the runtime promises about a tool call happens here and nowhere
else: timeout, retry (graded by side-effect strength), scope validation,
concurrency ceiling, error normalisation and tracing. Agents will call
``gateway.invoke(capability, payload)`` and never a tool function directly
(S3 migrates the nine existing call sites).

Two failure modes, deliberately different:

* **Contract violations raise** — an unregistered capability, or a scope the
  caller was not granted, is a programming/configuration error. Silently
  turning those into a failed ``ToolResult`` would hide a wiring bug behind
  "the tool failed", which is exactly the class of bug P0-W2 and D2' closed.
* **Runtime failures return** — timeouts and tool exceptions come back as
  ``ToolResult(ok=False, error=..., error_kind=...)`` so callers can degrade
  instead of crashing the node. The kind is data rather than a message
  format, because "the work never finished" and "the tool said no" call for
  different responses.

A third case has a channel of its own: a tool whose answer is neither success
nor failure — Ripple reporting that a simulation is still running, with the
``job_id`` needed to cancel or resume it — raises :class:`DomainOutcome`. That
arrives as ``ErrorKind.DOMAIN`` with the payload in ``ToolResult.domain``,
*returned*, not swallowed: it is an answer the caller must be able to read. It
is never retried, because asking again costs another simulation and cannot
change the answer.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from backend.harness.runtime import get_policy, is_default_policy
from backend.services.tool_budget import budget_enabled, project_capability
from backend.tools.runtime.account_gate import (
    AccountSlot,
    AccountSlotTimeoutError,
    acquire_account_slot,
)
from backend.tools.runtime.models import DomainOutcome, ErrorKind, ToolResult, ToolSpec
from backend.tools.runtime.registry import ToolRegistry, UnknownCapabilityError
from backend.tools.runtime.untrusted import sanitize_external_payload

logger = logging.getLogger("xhs_growth.tools.gateway")

__all__ = [
    "PermissionDeniedError",
    "Sleeper",
    "ToolGateway",
    "TraceSink",
]

_ACCOUNT_PAYLOAD_KEY = "account_id"
"""Payload field that identifies the account a call acts for.

The gate key convention: with it, ``max_concurrency`` is a **per-account**
ceiling (``capability|account``); without it the ceiling stays per capability
(``capability``), which is what the old process-local semaphore did.
"""


def _gate_key(spec: ToolSpec, data: Mapping[str, Any]) -> str:
    """Slot-gate identity for one invocation (see ``_ACCOUNT_PAYLOAD_KEY``)."""
    account = str(data.get(_ACCOUNT_PAYLOAD_KEY) or "").strip()
    if account:
        return f"{spec.capability}|{account}"
    return spec.capability


def _effective_limits(spec: ToolSpec) -> tuple[int | None, float | None]:
    """Concurrency ceiling and timeout actually applied to one call.

    The default policy returns the spec's own declaration *without* asking the
    production catalogue: registries are not always the catalogue (tests and
    embeddings register capabilities it does not know), so a default-policy
    lookup would raise ``UnknownCapabilityError`` where today's code never
    looked anything up.  A variant policy is authoritative — its
    :class:`~backend.harness.policy.ToolLimits` is the complete declaration —
    but a capability the variant does not describe still falls back to the spec
    (``UnknownCapabilityError`` is a ``KeyError``).
    """
    policy = get_policy()
    if is_default_policy(policy):
        return spec.max_concurrency, spec.effective_timeout_s
    try:
        limits = policy.tool_limits(spec.capability)
    except KeyError:
        return spec.max_concurrency, spec.effective_timeout_s
    if limits.max_concurrency is not None and limits.max_concurrency < 1:
        raise ValueError(
            f"policy tool_limits({spec.capability!r}) declared max_concurrency="
            f"{limits.max_concurrency!r}; it must be >= 1 or None"
        )
    if limits.timeout_s is not None and limits.timeout_s <= 0:
        raise ValueError(
            f"policy tool_limits({spec.capability!r}) declared timeout_s="
            f"{limits.timeout_s!r}; it must be > 0 or None"
        )
    return limits.max_concurrency, limits.timeout_s


TraceSink = Callable[[Mapping[str, Any]], Awaitable[None]]
"""Where Gateway trace events go (best-effort; never breaks a call).

Shape: ``{"kind": "tool", "event", "capability", "thread_id", "ok", "attempts",
"elapsed_ms", "error", "error_kind", "domain_reason", "degraded",
"side_effect", "scopes"}``. ``event`` is ``"invoke"`` for a call that ran, and
``"skipped"`` for a call the caller decided not to make
(:meth:`ToolGateway.trace_skipped` writes those; they also carry ``reason``,
``missing_scopes`` and the ``account_id`` whose grant was missing). S2 keeps
this a plain callback so the runtime stays free of a DB dependency; wiring it
to the ``workflow_events`` tier happens where a thread id exists.

``domain_reason`` is the machine-readable verdict only — not ``ToolResult.domain``.
That payload can hold prediction bodies, and the same rule as telemetry for
context recall applies: an event says what happened, the bodies belong behind
an explicit, sanitised export.

``scopes`` is ``"checked"`` / ``"unchecked"`` / ``"missing"`` / ``"none"``, and
it exists because the scope check is *opt-in*: a capability that declares
``auth_scope`` is only enforced when the caller passes ``granted_scopes``, and
``None`` reads as "unchecked" rather than "denied". Without this field a
decorative requirement and a satisfied one look identical from the outside —
which is how seven scoped capabilities came to have no checked call site
without anyone noticing. It reports what happened to *this* call, not whether
the capability is safe.

``missing`` is the fourth state and it exists because the first three are all
about calls that reached the Gateway: a requirement that was evaluated at the
*call site* and found unmet leaves a skipped event, not an invocation. Without
it, "we never asked because we hold no ``xhs:read``" and "this capability has
no requirement" both looked like nothing happened (see ``trace_skipped``).
"""

Sleeper = Callable[[float], Awaitable[None]]
"""Injectable backoff sleep — tests pass a no-op to avoid real waiting."""


class PermissionDeniedError(PermissionError):
    """The caller was not granted every scope the capability requires."""

    def __init__(self, capability: str, missing: tuple[str, ...]) -> None:
        self.capability = capability
        self.missing = missing
        super().__init__(f"{capability}: missing required scope(s): {', '.join(missing)}")


def _value_degraded(value: Any) -> bool:
    """Let a tool report partial data through its own return value."""
    return isinstance(value, Mapping) and value.get("degraded") is True


def _scope_state(spec: ToolSpec, granted: tuple[str, ...] | None) -> str:
    """What actually happened to this call's requirement, for the trace.

    ``none`` means the capability declares no scope, so there was nothing to
    check; ``unchecked`` means it declares one and the caller passed no
    ``granted_scopes``; ``checked`` means the requirement was applied and
    satisfied (a violation raises before this point and never produces an
    event). Reported as data rather than a boolean because the interesting
    state is the *third* one: a requirement that exists and was skipped.

    The fourth value (``missing``) is deliberately **not** produced here: this
    function describes calls that reached the Gateway, and a call whose
    requirement fails locally never gets that far. ``trace_skipped`` writes
    that state, so "the Gateway said no" and "the call site never asked" stay
    distinguishable in the log.
    """
    if not spec.auth_scope:
        return "none"
    return "unchecked" if granted is None else "checked"


class ToolGateway:
    """Invoke capabilities through one auditable path.

    ``registry`` supplies declarations and implementations; ``trace`` (if
    given) receives one event per invocation; ``sleeper`` is injectable so
    retry backoff is testable without real time passing.
    """

    def __init__(
        self,
        registry: ToolRegistry,
        *,
        trace: TraceSink | None = None,
        sleeper: Sleeper | None = None,
    ) -> None:
        self._registry = registry
        self._trace = trace
        self._sleep: Sleeper = sleeper or asyncio.sleep

    @property
    def registry(self) -> ToolRegistry:
        return self._registry

    async def invoke(
        self,
        capability: str,
        payload: Mapping[str, Any] | None = None,
        *,
        thread_id: str = "",
        granted_scopes: tuple[str, ...] | None = None,
    ) -> ToolResult:
        """Run one capability. Raises on contract violations, returns on
        runtime failures (see module docstring)."""
        entry = self._registry.get(capability)  # raises UnknownCapabilityError
        spec = entry.spec
        data = dict(payload or {})
        self._check_scopes(spec, granted_scopes)
        scope_state = _scope_state(spec, granted_scopes)
        max_concurrency, timeout_s = _effective_limits(spec)
        # Ledger #81 (opt-in): under sustained rate-limit/timeout pressure the
        # window stops the retry loop from amplifying load.  Unset switch keeps
        # the declared policy exactly.
        from backend.services.stress_policy import cap_retry_budget, stress_decision

        stress = stress_decision()
        attempts_allowed = cap_retry_budget(spec.retry_policy.max_attempts, decision=stress)

        started = time.perf_counter()
        attempts = 0
        last_error = ""
        last_kind: ErrorKind | None = None
        slot: AccountSlot | None = None
        if max_concurrency:
            try:
                slot = await acquire_account_slot(
                    key=_gate_key(spec, data),
                    limit=max_concurrency,
                    # The gate needs a finite wait budget; when a variant removes
                    # the timeout ("wait as long as needed"), the spec's declared
                    # ceiling still bounds the queue wait.
                    wait_timeout_s=timeout_s if timeout_s is not None else spec.effective_timeout_s,
                )
            except AccountSlotTimeoutError as exc:
                # The call never started — no side effect anywhere — so this
                # comes back as a plain timeout with ``attempts=0`` rather
                # than raising at the caller.
                return await self._finish(
                    spec,
                    ToolResult(
                        capability=capability,
                        ok=False,
                        error=str(exc),
                        error_kind=ErrorKind.TIMEOUT,
                        elapsed_ms=(time.perf_counter() - started) * 1000.0,
                        attempts=0,
                    ),
                    thread_id,
                    scope_state,
                    stress=stress,
                )
        try:
            for attempt in range(1, attempts_allowed + 1):
                attempts = attempt
                try:
                    value = await asyncio.wait_for(entry.fn(data), timeout=timeout_s)
                except DomainOutcome as exc:
                    # The tool has an answer, and the answer *is* the payload —
                    # so this returns immediately instead of joining the retry
                    # loop below. Re-asking would cost another simulation and
                    # cannot change a verdict that has already been reached.
                    return await self._finish(
                        spec,
                        ToolResult(
                            capability=capability,
                            ok=False,
                            error=f"domain outcome: {exc.reason}",
                            error_kind=ErrorKind.DOMAIN,
                            domain=dict(exc.payload),
                            elapsed_ms=(time.perf_counter() - started) * 1000.0,
                            attempts=attempts,
                        ),
                        thread_id,
                        scope_state,
                        stress=stress,
                    )
                except TimeoutError:
                    last_error = (
                        f"timeout after {timeout_s:g}s"
                        if timeout_s is not None
                        else "timeout (no policy limit)"
                    )
                    last_kind = ErrorKind.TIMEOUT
                except Exception as exc:  # tool failure → normalised, not raised
                    last_error = f"{type(exc).__name__}: {exc}"
                    last_kind = ErrorKind.EXCEPTION
                else:
                    if spec.external_content:
                        value = sanitize_external_payload(value)
                    # Degraded is a property of what the *tool* said, not of how
                    # much of it we later kept — measure it before any trim.
                    degraded = attempts > 1 or _value_degraded(value)
                    projection: Mapping[str, Any] = {}
                    full_value: Any | None = None
                    if budget_enabled():
                        original_value = value
                        report, value = project_capability(spec.capability, value)
                        projection = report.as_dict()
                        if report.trimmed:
                            # ``report`` describes the projection, so the trim
                            # never happens without the audit trail: the full
                            # payload rides along for a caller that needs it.
                            full_value = original_value
                    return await self._finish(
                        spec,
                        ToolResult(
                            capability=capability,
                            ok=True,
                            value=value,
                            elapsed_ms=(time.perf_counter() - started) * 1000.0,
                            attempts=attempts,
                            degraded=degraded,
                            untrusted=spec.external_content,
                            projection=projection,
                            full_value=full_value,
                        ),
                        thread_id,
                        scope_state,
                        stress=stress,
                    )

                if attempt < attempts_allowed:
                    if spec.retry_policy.requires_idempotency_key and not data.get(
                        "idempotency_key"
                    ):
                        # Refusing to retry a write without a key is the whole
                        # point of the flag — say so instead of silently
                        # repeating a side effect.
                        last_error += " (not retried: no idempotency_key in payload)"
                        break
                    if spec.retry_policy.backoff_s:
                        await self._sleep(spec.retry_policy.backoff_s)

            return await self._finish(
                spec,
                ToolResult(
                    capability=capability,
                    ok=False,
                    error=last_error,
                    error_kind=last_kind,
                    elapsed_ms=(time.perf_counter() - started) * 1000.0,
                    attempts=attempts,
                ),
                thread_id,
                scope_state,
                stress=stress,
            )
        finally:
            if slot is not None:
                await slot.release()

    async def trace_skipped(
        self,
        capability: str,
        *,
        granted: Sequence[str],
        account_id: str = "",
        thread_id: str = "",
    ) -> None:
        """Record that a call site declined to invoke for lack of a declared scope.

        The Gateway writes one ``event:"invoke"`` per call that ran. A call the
        caller decided **not** to make never reaches :meth:`invoke`, so before
        this method its absence was the one state the trace could not show:
        reads skipped because the account holds no ``xhs:read`` looked exactly
        like reads that were never planned (the cost §9.6 recorded when the
        read paths started enforcing their declaration).

        Two fields keep this from being mistaken for a failed invocation:
        ``event:"skipped"`` and ``attempts:0``. ``ok`` is ``False`` because a
        call that was not attempted is not a success.

        ``missing_scopes`` is recomputed from the catalogue's declaration, not
        taken from the caller — an event must not be able to claim a
        requirement the capability does not declare. The mirror of that rule is
        "never invent a denial": a grant that satisfies the declaration (a call
        site skipping something it may call), or a capability the catalogue
        does not know, emits **nothing** and only logs. Best-effort like every
        trace write: it never raises at the caller.
        """
        try:
            spec = self._registry.get(capability).spec
        except UnknownCapabilityError:
            # Cannot describe what was skipped (side effect, declared scopes).
            # Writing a guessed event would be worse than a log line.
            logger.warning("skip trace ignored: unknown capability %r", capability)
            return
        missing = tuple(scope for scope in spec.auth_scope if scope not in granted)
        if not missing:
            logger.warning(
                "skip trace ignored: %s declares %s, the grant satisfies it",
                capability,
                tuple(spec.auth_scope),
            )
            return
        await self._emit(
            {
                "kind": "tool",
                "event": "skipped",
                "capability": spec.capability,
                "side_effect": spec.side_effect.value,
                "thread_id": thread_id,
                "account_id": account_id,
                "ok": False,
                "attempts": 0,
                "elapsed_ms": 0.0,
                "error": f"missing required scope(s): {', '.join(missing)}",
                "error_kind": "",
                "domain_reason": "",
                "degraded": False,
                "scopes": "missing",
                "reason": "missing_scope",
                "missing_scopes": list(missing),
            }
        )

    def _check_scopes(self, spec: ToolSpec, granted: tuple[str, ...] | None) -> None:
        """No ``granted_scopes`` means "not checked here" (S3+ passes them)."""
        if granted is None or not spec.auth_scope:
            return
        missing = tuple(scope for scope in spec.auth_scope if scope not in granted)
        if missing:
            raise PermissionDeniedError(spec.capability, missing)

    async def _emit(self, event: Mapping[str, Any]) -> None:
        """Hand one event to the sink; telemetry never breaks a call."""
        if self._trace is None:
            return
        try:
            await self._trace(event)
        except Exception as exc:
            logger.debug("gateway trace emission failed: %s", exc)

    async def _finish(
        self,
        spec: ToolSpec,
        result: ToolResult,
        thread_id: str,
        scope_state: str,
        *,
        stress: Any = None,
    ) -> ToolResult:
        """Emit the trace event (best-effort) and hand the result back."""
        recovery: dict[str, Any] = {}
        if not result.ok and result.error_kind in (ErrorKind.EXCEPTION, ErrorKind.TIMEOUT):
            from backend.services.tool_recovery import plan_capability_recovery

            plan = plan_capability_recovery(
                spec.capability,
                result.error_kind.value,
            )
            if plan is not None:
                recovery = dict(plan)
                result = result.model_copy(update={"recovery": recovery})
        event: dict[str, Any] = {
            "kind": "tool",
            "event": "invoke",
            "capability": spec.capability,
            "side_effect": spec.side_effect.value,
            "thread_id": thread_id,
            "ok": result.ok,
            "attempts": result.attempts,
            "elapsed_ms": round(result.elapsed_ms, 3),
            "error": result.error,
            "error_kind": result.error_kind.value if result.error_kind is not None else "",
            "domain_reason": str(result.domain.get("reason", "")),
            "degraded": result.degraded,
            "untrusted": result.untrusted,
            "scopes": scope_state,
        }
        if result.projection:
            # Only present when the payload budget ran (ledger #46), so a
            # deployment that leaves the switch off keeps today's key set
            # exactly — the promise is about the event, not just the result.
            event["projection"] = str(result.projection.get("mode", ""))
            event["payload_chars"] = int(result.projection.get("original_chars", 0))
            event["projected_chars"] = int(result.projection.get("projected_chars", 0))
            event["retention_ratio"] = float(result.projection.get("retention_ratio", 0.0))
            event["projection_applied"] = bool(result.projection.get("trimmed", False))
            event["projection_dropped"] = list(result.projection.get("dropped_keys", []))
        if stress is not None:
            # Ledger #81: only present when the governor is on, so the default
            # trace key set is unchanged.  This is the pressure the *call*
            # started under, not the state after its own outcome.
            event["stress_mode"] = str(stress.mode)
            event["stress_lambda"] = float(stress.lambda_hat)
            event["retry_cap"] = 1 if stress.disable_reflexion else spec.retry_policy.max_attempts
        if recovery:
            event["recovery_action"] = str(recovery.get("action", ""))
            event["recovery_fallbacks"] = list(recovery.get("fallbacks", []))
        await self._emit(event)
        from backend.services.stress_policy import record_tool_outcome

        record_tool_outcome(
            ok=result.ok,
            error=result.error,
            timed_out=result.error_kind is ErrorKind.TIMEOUT,
        )
        return result
