"""P1c-S2 contract tests: the Gateway's single invocation path.

Everything the runtime promises about a tool call is asserted here against
fake capabilities — no real tool is ever invoked, so the tests stay fast and
deterministic (backoff sleeps are injected away).
"""

import asyncio
from collections.abc import Mapping
from typing import Any

import pytest

from backend.tools.runtime import (
    DomainOutcome,
    ErrorKind,
    LatencyClass,
    PermissionDeniedError,
    RetryPolicy,
    SideEffect,
    ToolGateway,
    ToolRegistry,
    ToolSpec,
    UnknownCapabilityError,
    adapt_tool,
)


def _spec(
    capability: str = "demo.echo",
    *,
    side_effect: SideEffect = SideEffect.PURE,
    max_attempts: int = 1,
    requires_idempotency_key: bool = False,
    backoff_s: float = 0.0,
    timeout_s: float | None = 1.0,
    auth_scope: tuple[str, ...] = (),
    max_concurrency: int | None = None,
) -> ToolSpec:
    return ToolSpec(
        capability=capability,
        summary="test double",
        side_effect=side_effect,
        latency=LatencyClass.FAST,
        retry_policy=RetryPolicy(
            max_attempts=max_attempts,
            backoff_s=backoff_s,
            requires_idempotency_key=requires_idempotency_key,
        ),
        timeout_s=timeout_s,
        auth_scope=auth_scope,
        max_concurrency=max_concurrency,
    )


async def _ok(payload: Mapping[str, Any]) -> str:
    """A double with the Gateway's own contract: one payload mapping in.

    Registered raw, *not* through ``adapt_tool`` — the adapter's job is to
    turn a real tool's signature into this shape, and tests that are only
    about scopes or tracing should not smuggle in that other convention.
    """
    return "ok"


class _Recorder:
    """Captures trace events and backoff sleeps without real time passing."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.sleeps: list[float] = []

    async def trace(self, event: Any) -> None:
        self.events.append(dict(event))

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


def _gateway(
    fn,
    *,
    spec: ToolSpec | None = None,
    recorder: _Recorder | None = None,
    trace_raises: bool = False,
) -> tuple[ToolGateway, _Recorder]:
    registry = ToolRegistry()
    registry.register(spec or _spec(), fn)
    recorder = recorder or _Recorder()

    async def trace(event: Any) -> None:
        if trace_raises:
            raise RuntimeError("telemetry backend down")
        await recorder.trace(event)

    gateway = ToolGateway(
        registry, trace=trace if (recorder or trace_raises) else None, sleeper=recorder.sleep
    )
    return gateway, recorder


@pytest.fixture(autouse=True)
def _local_slot_gates_only(monkeypatch):
    """Deterministic degraded mode: the PG half never engages in these tests.

    The gate under test is ``account_gate``'s; here only the gateway's own
    wiring matters, so the distributed half is pinned *off* rather than left
    to ambient pool state (a "passed" run must not depend on whether some
    other test left a pool behind).
    """
    monkeypatch.setattr("backend.db.pool.is_pool_ready", lambda: False)
    from backend.tools.runtime.account_gate import reset_account_gates_for_tests

    reset_account_gates_for_tests()
    yield
    reset_account_gates_for_tests()


class TestSuccessPath:
    @pytest.mark.asyncio
    async def test_returns_value_and_metadata(self):
        async def echo(payload: dict[str, Any]) -> dict[str, Any]:
            return {"echo": payload}

        gateway, recorder = _gateway(echo)
        result = await gateway.invoke("demo.echo", {"a": 1})
        assert result.ok is True
        assert result.value == {"echo": {"a": 1}}
        assert result.attempts == 1
        assert result.degraded is False
        assert result.elapsed_ms >= 0
        assert result.error == ""
        assert len(recorder.events) == 1

    @pytest.mark.asyncio
    async def test_no_payload_is_fine(self):
        async def nothing(payload: dict[str, Any]) -> str:
            return "ok"

        gateway, _ = _gateway(nothing)
        assert (await gateway.invoke("demo.echo")).ok is True

    @pytest.mark.asyncio
    async def test_sync_tool_works_through_the_gateway(self):
        """adapt_tool's contract, exercised end to end."""

        def double(value: int = 0) -> int:
            return value * 2

        gateway, _ = _gateway(adapt_tool(double))
        result = await gateway.invoke("demo.echo", {"value": 21})
        assert result.value == 42

    @pytest.mark.asyncio
    async def test_tool_reported_degradation_is_passed_through(self):
        async def partial(payload: dict[str, Any]) -> dict[str, Any]:
            return {"items": [1], "degraded": True}

        gateway, _ = _gateway(partial)
        result = await gateway.invoke("demo.echo")
        assert result.ok is True
        assert result.degraded is True


class TestRuntimeFailures:
    @pytest.mark.asyncio
    async def test_timeout_is_normalised_not_raised(self):
        async def hangs(payload: dict[str, Any]) -> None:
            await asyncio.sleep(10)

        gateway, _ = _gateway(hangs, spec=_spec(timeout_s=0.01))
        result = await gateway.invoke("demo.echo")
        assert result.ok is False
        assert "timeout after 0.01s" in result.error
        assert result.error_kind is ErrorKind.TIMEOUT
        assert result.attempts == 1

    @pytest.mark.asyncio
    async def test_tool_exception_is_normalised(self):
        async def boom(payload: dict[str, Any]) -> None:
            raise ValueError("bad input")

        gateway, _ = _gateway(boom)
        result = await gateway.invoke("demo.echo")
        assert result.ok is False
        assert result.error == "ValueError: bad input"
        assert result.error_kind is ErrorKind.EXCEPTION

    @pytest.mark.asyncio
    async def test_the_kind_survives_a_retry_that_then_succeeds(self):
        """A recovered call is a success, so it carries no kind at all."""
        calls = 0

        async def flaky(payload: dict[str, Any]) -> str:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ConnectionError("transient")
            return "recovered"

        gateway, _ = _gateway(flaky, spec=_spec(max_attempts=3, backoff_s=0.5))
        result = await gateway.invoke("demo.echo")
        assert result.error_kind is None

    @pytest.mark.asyncio
    async def test_retry_then_success_is_marked_degraded(self):
        calls = 0

        async def flaky(payload: dict[str, Any]) -> str:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ConnectionError("transient")
            return "recovered"

        gateway, recorder = _gateway(flaky, spec=_spec(max_attempts=3, backoff_s=0.5))
        result = await gateway.invoke("demo.echo")
        assert result.ok is True
        assert result.value == "recovered"
        assert result.attempts == 2
        assert result.degraded is True
        assert recorder.sleeps == [0.5]

    @pytest.mark.asyncio
    async def test_retries_are_exhausted(self):
        calls = 0

        async def always_down(payload: dict[str, Any]) -> None:
            nonlocal calls
            calls += 1
            raise ConnectionError("nope")

        gateway, recorder = _gateway(always_down, spec=_spec(max_attempts=2, backoff_s=0.1))
        result = await gateway.invoke("demo.echo")
        assert result.ok is False
        assert result.attempts == 2
        assert calls == 2
        assert len(recorder.sleeps) == 1  # between the two attempts only
        assert "ConnectionError" in result.error


class TestDomainOutcomes:
    """A tool's own verdict is an answer, so it gets a channel of its own.

    Reading these as successes (the ``{"error": ...}`` shape) let a Ripple
    timeout be traced as ``ok=True``; reading them as plain timeouts (letting
    ``RippleTimeoutError`` through, since it subclasses ``TimeoutError``)
    stripped the ``job_id`` and left the job uncancellable. Both are asserted
    against here so neither can come back.
    """

    @pytest.mark.asyncio
    async def test_the_payload_arrives_intact(self):
        async def verdict(payload: dict[str, Any]) -> None:
            raise DomainOutcome("timeout", ripple_job_id="job-1", max_wait=900.0)

        gateway, _ = _gateway(verdict)
        result = await gateway.invoke("demo.echo")
        assert result.ok is False
        assert result.error_kind is ErrorKind.DOMAIN
        assert result.error == "domain outcome: timeout"
        assert result.value is None
        assert result.domain["reason"] == "timeout"
        assert result.domain["ripple_job_id"] == "job-1"
        assert result.domain["max_wait"] == 900.0

    @pytest.mark.asyncio
    async def test_a_verdict_is_never_retried(self):
        """Retrying an answer cannot change it — it only pays for it twice.

        The spec below *is* retryable, so this fails if the domain branch is
        ever folded back into the retry loop.
        """
        calls = 0

        async def verdict(payload: dict[str, Any]) -> None:
            nonlocal calls
            calls += 1
            raise DomainOutcome("timeout", ripple_job_id="job-1")

        gateway, recorder = _gateway(verdict, spec=_spec(max_attempts=3, backoff_s=0.5))
        result = await gateway.invoke("demo.echo")
        assert calls == 1
        assert result.attempts == 1
        assert recorder.sleeps == []

    @pytest.mark.asyncio
    async def test_the_trace_carries_the_reason_but_not_the_body(self):
        """An event says what happened; bodies belong behind an export.

        Same rule as the context-recall telemetry in P1b: ``domain`` can hold a
        prediction body, and a trace row is not where those live.
        """

        async def verdict(payload: dict[str, Any]) -> None:
            raise DomainOutcome("unavailable", ripple_prediction={"estimated_reach": 5000})

        gateway, recorder = _gateway(verdict)
        await gateway.invoke("demo.echo", thread_id="t-1")
        event = recorder.events[0]
        assert event["error_kind"] == "domain"
        assert event["domain_reason"] == "unavailable"
        assert "ripple_prediction" not in event
        assert "estimated_reach" not in str(event)


class TestIdempotencyKey:
    def _write_spec(self, **overrides: Any) -> ToolSpec:
        return _spec(
            side_effect=SideEffect.SIDE_EFFECTING,
            max_attempts=2,
            requires_idempotency_key=True,
            **overrides,
        )

    @pytest.mark.asyncio
    async def test_write_without_key_is_not_retried(self):
        """The whole point of the flag: never repeat a side effect blindly."""
        calls = 0

        async def publish(payload: dict[str, Any]) -> None:
            nonlocal calls
            calls += 1
            raise ConnectionError("dropped")

        gateway, _ = _gateway(publish, spec=self._write_spec())
        result = await gateway.invoke("demo.echo", {"title": "x"})
        assert result.ok is False
        assert result.attempts == 1
        assert calls == 1
        assert "no idempotency_key" in result.error

    @pytest.mark.asyncio
    async def test_write_with_key_is_retried(self):
        calls = 0

        async def publish(payload: dict[str, Any]) -> str:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ConnectionError("dropped")
            return "published"

        gateway, _ = _gateway(publish, spec=self._write_spec())
        result = await gateway.invoke("demo.echo", {"idempotency_key": "abc"})
        assert result.ok is True
        assert result.attempts == 2
        assert calls == 2


class TestContractViolations:
    @pytest.mark.asyncio
    async def test_unknown_capability_raises(self):
        gateway, _ = _gateway(_ok)
        with pytest.raises(UnknownCapabilityError):
            await gateway.invoke("demo.missing")

    @pytest.mark.asyncio
    async def test_missing_scope_raises(self):
        gateway, _ = _gateway(_ok, spec=_spec(auth_scope=("xhs:write",)))
        with pytest.raises(PermissionDeniedError) as exc_info:
            await gateway.invoke("demo.echo", granted_scopes=("xhs:read",))
        assert exc_info.value.missing == ("xhs:write",)

    @pytest.mark.asyncio
    async def test_granted_scope_passes(self):
        gateway, _ = _gateway(_ok, spec=_spec(auth_scope=("xhs:read",)))
        result = await gateway.invoke("demo.echo", granted_scopes=("xhs:read",))
        assert result.ok is True

    @pytest.mark.asyncio
    async def test_none_scopes_means_not_checked(self):
        """S2 does not invent an identity context; callers opt in."""
        gateway, _ = _gateway(_ok, spec=_spec(auth_scope=("xhs:read",)))
        assert (await gateway.invoke("demo.echo")).ok is True

    @pytest.mark.asyncio
    async def test_payload_reaches_the_tool_as_one_mapping(self):
        """The Gateway's contract is ``fn(payload)``, positionally.

        ``adapt_tool`` is what turns a real tool's signature into this shape —
        so the two conventions ("the payload is one mapping" vs "the payload's
        keys are the arguments") live on opposite sides of this seam. Pinned
        here because mixing them up is silent, not loud.
        """
        seen: list[Any] = []

        async def capture(payload: Mapping[str, Any]) -> str:
            seen.append(dict(payload))
            return "ok"

        gateway, _ = _gateway(capture)
        await gateway.invoke("demo.echo", {"a": 1})
        assert seen == [{"a": 1}]


class TestTracing:
    @pytest.mark.asyncio
    async def test_event_carries_the_audit_fields(self):
        async def boom(payload: dict[str, Any]) -> None:
            raise ValueError("x")

        gateway, recorder = _gateway(boom)
        await gateway.invoke("demo.echo", thread_id="t-1")
        event = recorder.events[0]
        assert event["kind"] == "tool"
        assert event["capability"] == "demo.echo"
        assert event["thread_id"] == "t-1"
        assert event["ok"] is False
        assert event["error_kind"] == "exception"
        assert event["attempts"] == 1
        assert event["side_effect"] == "pure"
        assert "elapsed_ms" in event
        # A capability that declares no scope has nothing to report here.
        assert event["scopes"] == "none"

    @pytest.mark.asyncio
    async def test_a_skipped_scope_check_is_recorded_as_skipped(self):
        """The trace must distinguish "satisfied" from "never asked".

        ``granted_scopes=None`` reads as *unchecked*, so a capability can declare
        ``auth_scope`` and still be called without it being applied. Recording
        that is what keeps the declaration from looking enforced when it is not.
        """
        gateway, recorder = _gateway(_ok, spec=_spec(auth_scope=("xhs:write",)))
        await gateway.invoke("demo.echo")
        assert recorder.events[0]["scopes"] == "unchecked"

    @pytest.mark.asyncio
    async def test_an_enforced_scope_is_recorded_as_checked(self):
        gateway, recorder = _gateway(_ok, spec=_spec(auth_scope=("xhs:write",)))
        await gateway.invoke("demo.echo", granted_scopes=("xhs:write",))
        assert recorder.events[0]["scopes"] == "checked"

    @pytest.mark.asyncio
    async def test_a_call_the_caller_skipped_is_recorded_as_skipped(self):
        """票 5j — a call never attempted is a fact, not an absence.

        The Gateway only writes events for calls that reached it, so the read
        paths that started enforcing ``xhs:read`` (§9.6 / 5g) had one state with
        no trace at all: "the account holds no ``xhs:read``, so we never asked".
        ``trace_skipped`` writes it, and the fields below are what keep it from
        masquerading as a failed invocation.
        """
        gateway, recorder = _gateway(_ok, spec=_spec(auth_scope=("xhs:read", "xhs:write")))

        await gateway.trace_skipped(
            "demo.echo", granted=("xhs:write",), account_id="acc-7", thread_id="t-1"
        )

        event = recorder.events[0]
        assert event["kind"] == "tool"
        assert event["event"] == "skipped"
        assert event["capability"] == "demo.echo"
        assert event["side_effect"] == "pure"
        assert event["thread_id"] == "t-1"
        assert event["account_id"] == "acc-7"
        assert event["ok"] is False
        assert event["attempts"] == 0, "a call that never started made no attempts"
        assert event["elapsed_ms"] == 0.0
        # Derived from the declaration, not echoed from the caller.
        assert event["missing_scopes"] == ["xhs:read"]
        assert event["scopes"] == "missing"


class TestASkipIsNeverInvented:
    """The mirror rule of "failure is not data": a trace must not claim a denial.

    ``trace_skipped`` recomputes what is missing from the catalogue's
    declaration. When nothing *is* missing, the honest report is no event —
    the caller bug is a log line, not a fabricated fact in the timeline.
    """

    @pytest.mark.asyncio
    async def test_a_satisfied_declaration_records_nothing(self):
        gateway, recorder = _gateway(_ok, spec=_spec(auth_scope=("xhs:read",)))
        await gateway.trace_skipped("demo.echo", granted=("xhs:read",))
        assert recorder.events == []

    @pytest.mark.asyncio
    async def test_a_capability_that_declares_no_scope_records_nothing(self):
        gateway, recorder = _gateway(_ok, spec=_spec())
        await gateway.trace_skipped("demo.echo", granted=())
        assert recorder.events == []

    @pytest.mark.asyncio
    async def test_an_unknown_capability_is_not_described_anyway(self):
        """No spec ⇒ no honest ``side_effect`` / ``missing_scopes`` to report."""
        gateway, recorder = _gateway(_ok, spec=_spec())
        await gateway.trace_skipped("demo.missing", granted=())
        assert recorder.events == []

    @pytest.mark.asyncio
    async def test_a_failing_sink_never_breaks_the_caller(self):
        gateway, _ = _gateway(_ok, spec=_spec(auth_scope=("xhs:read",)), trace_raises=True)
        # Outcome-valued like the timeout assertions: deleting the best-effort
        # guard makes the sink's exception escape, and an escaping exception
        # would otherwise be judged as a crash rather than as the failed answer
        # this test is about.
        outcome = "started"
        try:
            await gateway.trace_skipped("demo.echo", granted=())
        except Exception as exc:
            outcome = f"raised: {type(exc).__name__}"
        else:
            outcome = "returned"
        assert outcome == "returned"

    @pytest.mark.asyncio
    async def test_trace_failure_never_breaks_the_call(self):
        async def ok(payload: dict[str, Any]) -> str:
            return "fine"

        gateway, _ = _gateway(ok, trace_raises=True)
        result = await gateway.invoke("demo.echo")
        assert result.ok is True

    @pytest.mark.asyncio
    async def test_no_sink_means_no_events_and_no_error(self):
        gateway = ToolGateway(_registry_with(_ok, _spec()))
        assert (await gateway.invoke("demo.echo")).ok is True


def _registry_with(fn, spec: ToolSpec) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(spec, fn)
    return registry


class TestConcurrencyGate:
    @pytest.mark.asyncio
    async def test_ceiling_is_enforced(self):
        active = 0
        peak = 0

        async def slow(payload: dict[str, Any]) -> str:
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            return "done"

        gateway, _ = _gateway(slow, spec=_spec(max_concurrency=1))
        await asyncio.gather(*(gateway.invoke("demo.echo") for _ in range(4)))
        assert peak == 1

    @pytest.mark.asyncio
    async def test_no_ceiling_means_no_gate(self):
        active = 0
        peak = 0

        async def slow(payload: dict[str, Any]) -> str:
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            return "done"

        gateway, _ = _gateway(slow)
        await asyncio.gather(*(gateway.invoke("demo.echo") for _ in range(4)))
        assert peak > 1

    @pytest.mark.asyncio
    async def test_gate_is_released_after_failure(self):
        """A failed call must not leak its slot."""
        calls = 0

        async def boom(payload: dict[str, Any]) -> None:
            nonlocal calls
            calls += 1
            raise ValueError("x")

        gateway, _ = _gateway(boom, spec=_spec(max_concurrency=1))
        for _ in range(3):
            assert (await gateway.invoke("demo.echo")).ok is False
        assert calls == 3


class TestAccountKeyedGate:
    """``max_concurrency`` is per account once the payload names one."""

    @pytest.mark.asyncio
    async def test_the_same_account_is_serialised_and_different_accounts_are_not(self):
        active: dict[str, int] = {}
        peak: dict[str, int] = {}
        total_active = 0
        total_peak = 0

        async def slow(payload: dict[str, Any]) -> str:
            nonlocal total_active, total_peak
            account = str(payload.get("account_id") or "")
            active[account] = active.get(account, 0) + 1
            peak[account] = max(peak.get(account, 0), active[account])
            total_active += 1
            total_peak = max(total_peak, total_active)
            await asyncio.sleep(0.01)
            active[account] -= 1
            total_active -= 1
            return "done"

        gateway, _ = _gateway(slow, spec=_spec(max_concurrency=1))
        await asyncio.gather(
            *(gateway.invoke("demo.echo", {"account_id": "a1"}) for _ in range(2)),
            *(gateway.invoke("demo.echo", {"account_id": "a2"}) for _ in range(2)),
        )
        assert peak == {"a1": 1, "a2": 1}, "one in-flight per account"
        assert total_peak == 2, "two accounts must not share one ceiling"

    @pytest.mark.asyncio
    async def test_a_payload_without_an_account_keeps_the_capability_key(self):
        """Old behaviour, pinned: no account id -> one ceiling for the capability."""
        active = 0
        peak = 0

        async def slow(payload: dict[str, Any]) -> str:
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            return "done"

        gateway, _ = _gateway(slow, spec=_spec(max_concurrency=1))
        await asyncio.gather(
            gateway.invoke("demo.echo", {"account_id": ""}),
            gateway.invoke("demo.echo", {"account_id": ""}),
            gateway.invoke("demo.echo"),
        )
        assert peak == 1

    @pytest.mark.asyncio
    async def test_a_gate_timeout_comes_back_as_a_timeout_result(self):
        """No slot within the budget -> ToolResult timeout, never a raise.

        The holder takes the slot through the gate module directly so the
        two sides cannot share one timeout: the gateway's wait budget is its
        own spec timeout (0.05s), while the holder stays out of the way.
        """
        from backend.tools.runtime.account_gate import acquire_account_slot

        holder = await acquire_account_slot(key="demo.echo|a1", limit=1, wait_timeout_s=5.0)
        try:

            async def fast(payload: dict[str, Any]) -> str:
                return "ran"

            gateway, recorder = _gateway(fast, spec=_spec(max_concurrency=1, timeout_s=0.05))
            try:
                result = await asyncio.wait_for(
                    gateway.invoke("demo.echo", {"account_id": "a1"}), timeout=1.0
                )
            except TimeoutError:
                pytest.fail("gateway invoke hung waiting for the slot")
            assert result.ok is False
            assert result.error_kind is ErrorKind.TIMEOUT
            assert result.attempts == 0, "the call never started"
            assert "not acquired" in result.error
            assert recorder.events[-1]["attempts"] == 0
        finally:
            await holder.release()

    @pytest.mark.asyncio
    async def test_a_gate_timeout_leaks_nothing(self):
        """After the budget expires, a later call gets the slot once free."""
        from backend.tools.runtime.account_gate import acquire_account_slot

        holder = await acquire_account_slot(key="demo.echo|a1", limit=1, wait_timeout_s=5.0)

        async def fast(payload: dict[str, Any]) -> str:
            return "ran"

        gateway, _ = _gateway(fast, spec=_spec(max_concurrency=1, timeout_s=0.05))
        try:
            blocked = await asyncio.wait_for(
                gateway.invoke("demo.echo", {"account_id": "a1"}), timeout=1.0
            )
        except TimeoutError:
            pytest.fail("gateway invoke hung waiting for the slot")
        assert blocked.ok is False
        await holder.release()
        freed = await gateway.invoke("demo.echo", {"account_id": "a1"})
        assert freed.ok is True
        assert freed.value == "ran"
        again = await gateway.invoke("demo.echo", {"account_id": "a1"})
        assert again.ok is True, "the freed call must have returned its slot"


class TestCatalogueIntegration:
    @pytest.mark.asyncio
    async def test_gateway_reports_real_catalogue_metadata(self):
        """The Gateway must work off the real table, not just test doubles."""
        from backend.tools.runtime import build_registry

        registry = build_registry()
        gateway = ToolGateway(registry)
        spec = registry.spec("xhs.publish")
        assert spec.effective_timeout_s > 0
        assert gateway.registry is registry

    @pytest.mark.asyncio
    async def test_the_s2_pilot_runs_a_real_capability_end_to_end(self):
        """No doubles: a real catalogue entry, through the real Gateway.

        ``content.algorithmic_de_ai`` is the pilot precisely because it is the
        only capability that is pure *and* free *and* offline — everything
        else either spends money or touches the platform. It also rides on the
        MAPPING pass style being declared correctly, so this test fails if
        either the gateway or the binding regresses.
        """
        from backend.tools.runtime import build_registry

        gateway = ToolGateway(build_registry())
        result = await gateway.invoke(
            "content.algorithmic_de_ai",
            {"selected_title": "震惊！这个方法绝了", "body_text": "总之就是非常好用"},
        )
        assert result.ok is True, result.error
        assert result.value["selected_title"] == "震惊！这个方法绝了"
        assert result.value["method"] == "algorithmic"
        assert result.attempts == 1
        assert result.degraded is False


class TestStressGovernor:
    """Ledger #81 (opt-in): sustained pressure caps the retry loop."""

    @pytest.fixture(autouse=True)
    def _stress_env(self, monkeypatch):
        from backend.services.stress_policy import STRESS_ENV, reset_stress_window

        monkeypatch.delenv(STRESS_ENV, raising=False)
        reset_stress_window()
        yield
        reset_stress_window()

    @staticmethod
    def _seed_pressure(failures: int, successes: int) -> None:
        from backend.services.stress_policy import record_tool_outcome

        for _ in range(failures):
            record_tool_outcome(ok=False, error="HTTP 429 too many requests")
        for _ in range(successes):
            record_tool_outcome(ok=True)

    @pytest.mark.asyncio
    async def test_switch_off_keeps_the_declared_retries_and_event_keys(self):
        async def always_down(payload: dict[str, Any]) -> None:
            raise ConnectionError("nope")

        self._seed_pressure(2, 8)  # no-op: the switch is off
        gateway, recorder = _gateway(always_down, spec=_spec(max_attempts=3))

        result = await gateway.invoke("demo.echo")

        assert result.attempts == 3
        (event,) = recorder.events
        assert "stress_mode" not in event
        assert "retry_cap" not in event

    @pytest.mark.asyncio
    async def test_pressure_caps_retries_and_reports_the_mode(self, monkeypatch):
        from backend.services.stress_policy import STRESS_ENV

        monkeypatch.setenv(STRESS_ENV, "1")
        calls = 0

        async def always_down(payload: dict[str, Any]) -> None:
            nonlocal calls
            calls += 1
            raise ConnectionError("nope")

        self._seed_pressure(2, 8)  # 20% > 15% threshold
        gateway, recorder = _gateway(always_down, spec=_spec(max_attempts=3))

        result = await gateway.invoke("demo.echo")

        assert result.attempts == 1
        assert calls == 1
        (event,) = recorder.events
        assert event["stress_mode"] == "linear_react"
        assert event["retry_cap"] == 1

    @pytest.mark.asyncio
    async def test_healthy_window_keeps_the_declared_retries(self, monkeypatch):
        from backend.services.stress_policy import STRESS_ENV

        monkeypatch.setenv(STRESS_ENV, "1")
        calls = 0

        async def always_down(payload: dict[str, Any]) -> None:
            nonlocal calls
            calls += 1
            raise ConnectionError("nope")

        self._seed_pressure(0, 10)
        gateway, recorder = _gateway(always_down, spec=_spec(max_attempts=3))

        result = await gateway.invoke("demo.echo")

        assert result.attempts == 3
        assert calls == 3
        (event,) = recorder.events
        assert event["stress_mode"] == "reflexion"
        assert event["retry_cap"] == 3

    @pytest.mark.asyncio
    async def test_success_outcomes_feed_the_next_window(self, monkeypatch):
        from backend.services import stress_policy

        monkeypatch.setenv(stress_policy.STRESS_ENV, "1")

        async def ok_tool(payload: dict[str, Any]) -> str:
            return "ok"

        gateway, _ = _gateway(ok_tool)
        await gateway.invoke("demo.echo")
        await gateway.invoke("demo.echo")

        decision = stress_policy.stress_decision()

        assert decision is not None
        assert decision.degraded is False
        assert decision.reasons == ("pressure:0.0", "events:2")


class TestToolRecovery:
    """Ledger #81 companion: failed calls carry a deterministic next action."""

    @pytest.fixture(autouse=True)
    def _recovery_env(self, monkeypatch):
        from backend.services.tool_recovery import TOOL_RECOVERY_ENV

        monkeypatch.delenv(TOOL_RECOVERY_ENV, raising=False)
        yield

    async def _failing(self):
        async def down(payload: dict[str, Any]) -> None:
            raise ConnectionError("nope")

        return down

    @pytest.mark.asyncio
    async def test_switch_off_keeps_result_and_event_clean(self):
        gateway, recorder = _gateway(
            await self._failing(),
            spec=_spec(capability="xhs.publish", side_effect=SideEffect.SIDE_EFFECTING),
        )

        result = await gateway.invoke("xhs.publish")

        assert result.ok is False
        assert result.recovery == {}
        (event,) = recorder.events
        assert "recovery_action" not in event

    @pytest.mark.asyncio
    async def test_known_failure_replans_and_reports(self, monkeypatch):
        from backend.services.tool_recovery import TOOL_RECOVERY_ENV

        monkeypatch.setenv(TOOL_RECOVERY_ENV, "1")
        gateway, recorder = _gateway(
            await self._failing(),
            spec=_spec(capability="xhs.publish", side_effect=SideEffect.SIDE_EFFECTING),
        )

        result = await gateway.invoke("xhs.publish")

        assert result.ok is False
        assert result.recovery["action"] == "replan"
        (event,) = recorder.events
        assert event["recovery_action"] == "replan"
        assert event["recovery_fallbacks"] == [
            "offline_markdown_bundle",
            "human_review_copy",
        ]

    @pytest.mark.asyncio
    async def test_success_never_carries_recovery(self, monkeypatch):
        from backend.services.tool_recovery import TOOL_RECOVERY_ENV

        monkeypatch.setenv(TOOL_RECOVERY_ENV, "1")

        async def ok(payload: dict[str, Any]) -> str:
            return "ok"

        gateway, recorder = _gateway(ok, spec=_spec(capability="xhs.publish"))

        result = await gateway.invoke("xhs.publish")

        assert result.recovery == {}
        (event,) = recorder.events
        assert "recovery_action" not in event
