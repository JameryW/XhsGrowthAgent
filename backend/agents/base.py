"""Base agent class — shared logic for all Personal Growth OS sub-agents."""

from __future__ import annotations

import contextvars
import json
import logging
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar, cast

from pydantic import BaseModel

if TYPE_CHECKING:
    # BaseChatModel / BaseStore / XHSGrowthState are only used in annotations.
    # Importing them at module load drags in langchain_core.language_models →
    # langsmith.run_trees (~0.9s), langgraph.store.base, and state.schema →
    # langgraph.graph.message (~0.3s), on every import of backend.agents.base
    # — i.e. every agent/route import, including test collection. With
    # ``from __future__ import annotations`` they are strings, never evaluated
    # at runtime, so deferring to TYPE_CHECKING keeps the import chain light.
    from langchain_core.language_models import BaseChatModel
    from langgraph.store.base import BaseStore

    from backend.state.schema import XHSGrowthState
    from backend.tools.runtime.gateway import ToolGateway

from backend.config.models import TaskType
from backend.models.json_parsing import UNPARSED, parse_json_payload
from backend.models.router import get_model

logger = logging.getLogger("xhs_growth.agents")


def _retry_stall_signal(
    failures: list[tuple[Any, str]],
    *,
    window: int = 2,
) -> Any:
    """Stall signal for a structured-retry loop (P0-A consumer).

    Each rejected payload is one "event" carrying the correction text. Two
    identical corrections in a row mean the model is repeating the same
    failure — different from a loop that keeps producing *new* corrections
    (which is converging). The detector is imported lazily: this module is on
    every agent import path, and the state package pulls pydantic models the
    retry path does not otherwise need.

    Returns a :class:`backend.state.progress.ProgressSignal`; caller decides
    whether to act. Log-only today by design — see the call site.
    """
    from backend.state.progress import detect_progress

    events = [{"kind": "llm", "error": text} for _, text in failures]
    return detect_progress(events, window=window)


T = TypeVar("T", bound=BaseModel)


def _response_text(response: Any) -> str:
    """The text of a chat response, whatever shape the provider returned."""
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content
    # Some providers answer with content blocks; str() them exactly the way the
    # call sites did before this helper existed.
    return str(content)


# P0-W1 (task 09-11-p0-correctness-fixes): LLM perf entries live in a
# ContextVar, NOT on the agent instance. Agent classes are module-level
# singletons shared by every concurrent workflow on the single asyncio event
# loop; the old ``self._llm_perf_entries`` list leaked entries across tasks
# (cross-contaminated performance_log / cost attribution). Each asyncio task
# gets its own context, so set()/append inside execute() are invisible to
# sibling tasks — same isolation pattern as ``_tool_llm_cost`` in
# backend/agents/nodes/_base.py. Child tasks spawned by gather inside execute()
# inherit the context and mutate the SAME list object (append is visible;
# rebinding via set() is not — hence reset only at execute/__call__ scope).
_llm_perf_var: contextvars.ContextVar[list[dict[str, Any]] | None] = contextvars.ContextVar(
    "llm_perf_entries", default=None
)


class BaseAgent(ABC):
    """所有子 Agent 的基类"""

    task_type: TaskType = TaskType.ROUTING
    agent_name: str = "base"
    prompt_file: str = ""

    #: The capabilities this agent reaches through the Gateway (P1c-S4).
    #:
    #: Declared here so the L1 layer can describe them without importing the
    #: catalogue, and so the declaration is checkable: S5's AST gate compares
    #: this tuple against the capability literals the module actually passes
    #: to ``self.tools.invoke``. Declaring it does **not** put anything in a
    #: prompt — that is ``include_tool_schema`` below.
    tool_capabilities: tuple[str, ...] = ()

    #: Whether L1 reaches this agent's prompt. Off, deliberately, and the
    #: reason is not laziness: the model has no tool-calling channel until
    #: P2c, so a prompt that lists capabilities would describe an ability it
    #: cannot exercise — an invitation to emit tool-call syntax inside the
    #: JSON it is supposed to return — while costing tokens in every request.
    #: The channel is built and tested; flipping this per agent (they were
    #: designed to flip independently) is P2c's call, when the capability
    #: listing becomes true.
    include_tool_schema: bool = False

    def __init__(self) -> None:
        self._model: BaseChatModel | None = None
        self._prompt_template: dict[str, str] | None = None

    def tool_schema_layer(self) -> str:
        """This agent's L1 text, for ``RunContext.tool_schema``.

        ``""`` while the layer is off or the agent declares no capabilities —
        and the switch is checked *before* the registry is consulted, so an
        agent that has not opted in never pays to build the catalogue.
        """
        if not self.include_tool_schema or not self.tool_capabilities:
            return ""
        from backend.tools.runtime.bridge import tool_schema_section

        return tool_schema_section(self.tool_capabilities)

    # ── LLM perf entry capture (ContextVar-scoped, P0-W1) ──

    @staticmethod
    def _current_llm_perf_entries() -> list[dict[str, Any]]:
        """The live per-context llm perf entry list (created if absent)."""
        entries = _llm_perf_var.get()
        if entries is None:
            entries = []
            _llm_perf_var.set(entries)
        return entries

    @staticmethod
    def _drain_llm_perf() -> list[dict[str, Any]]:
        """Read (and detach) the accumulated llm perf entries for this context.

        Consumers that write telemetry use this instead of touching
        instance state — the returned list is owned by the caller afterwards.
        """
        entries = _llm_perf_var.get() or []
        _llm_perf_var.set([])
        return entries

    @property
    def model(self) -> BaseChatModel:
        if self._model is None:
            self._model = get_model(self.task_type.value)
        return self._model

    @property
    def tools(self) -> ToolGateway:
        """The shared Tool Gateway — the *only* way an agent reaches a tool.

        P1c-S3 replaced the direct ``from backend.tools.x import y`` calls
        with capability invocations, so timeout / retry / scope / tracing
        apply to every call by construction instead of by convention. The
        catalogue is not imported here at all: agents name a capability and
        the runtime decides how to run it (see ``backend.tools.runtime.bridge``).
        """
        from backend.tools.runtime.bridge import shared_gateway

        return shared_gateway()

    async def _llm_ainvoke(
        self,
        messages: list[Any],
        *,
        runnable: Any = None,
        model_kwargs: Mapping[str, Any] | None = None,
    ) -> Any:
        """Invoke the routed model and capture a kind:"llm" perf_log entry.

        Wraps :meth:`model.ainvoke` with timing + token/cost capture (via
        :func:`backend.agents.nodes._base.llm_perf_entry`). Entries accumulate
        on a per-asyncio-task ContextVar (P0-W1; formerly a shared instance
        list that cross-contaminated concurrent workflows); the node wrapper
        merges them with the node-level entry and emits the batch to the Event
        store. Reset per execute() via :meth:`_reset_llm_perf`. Best-effort: a
        capture failure never breaks the call.

        ``runnable`` replaces the model for this call — that is how a structured
        output runnable (``model.with_structured_output(...)``) gets invoked
        while still being accounted for. ``model_kwargs`` are bound onto the
        model instead (``response_format``, say). Both default to the plain
        routed model, so existing callers behave exactly as before.
        """
        from datetime import UTC, datetime

        from backend.agents.nodes._base import llm_perf_entry
        from backend.config.models import get_model_id_for_task

        started = datetime.now(UTC).isoformat()
        # ponytail: precise ainvoke wall-clock (perf_counter), separate from the
        # ISO started/completed pair used for cost-window filtering. The pair
        # above also covers entry-build overhead; ainvoke_ms isolates the call.
        import time

        target = runnable or (self.model.bind(**model_kwargs) if model_kwargs else self.model)
        _ainvoke_start = time.perf_counter()
        response = await target.ainvoke(messages)
        ainvoke_ms = (time.perf_counter() - _ainvoke_start) * 1000.0
        # ``with_structured_output(include_raw=True)`` answers with a dict
        # wrapping the message. The perf entry reads ``usage_metadata`` off
        # whatever it is handed, so passing the dict would record zero tokens
        # and put the cost dashboard back to $0 — unwrap before measuring.
        measured = response.get("raw") if isinstance(response, dict) else response
        try:
            entry = llm_perf_entry(
                self.agent_name,
                measured,
                get_model_id_for_task(self.task_type),  # routed model id
                started_at=started,
                completed_at=datetime.now(UTC).isoformat(),
            )
            if entry is not None:
                entry["ainvoke_ms"] = round(ainvoke_ms, 3)
                self._current_llm_perf_entries().append(entry)
        except Exception as exc:  # best-effort: never break the call
            logger.debug("llm perf entry capture failed: %s", exc)
        return response

    async def _llm_structured(
        self,
        messages: list[Any],
        output_model: type[T],
        *,
        validator: Callable[[T], str | None] | None = None,
        attempts_per_level: int = 2,
        accept_last_valid: bool = False,
        temperature: float | None = None,
    ) -> T:
        """Ask the model for ``output_model``, degrading rather than failing.

        Walks the chain declared in :mod:`backend.models.structured`
        strongest-first. A level whose call cannot even be made (the endpoint
        rejects ``response_format``, the provider has no tool calling) or whose
        payload does not validate hands the call to the next one. Within a level
        a failed validation is retried with the correction attached, because a
        model that produced a well-formed but unacceptable payload only needs to
        be told which field was wrong.

        ``validator`` is the semantic check — the one thing a schema cannot
        express. It returns ``None`` to accept, or the correction to send back.
        The correction is framed as ``【纠偏】…`` here rather than by each
        validator, so that a model always sees the same marker for "this is a
        correction to your last answer, not a new instruction".

        Two kinds of failure, two dispositions:

        * the payload is **malformed** (not an object, or the schema rejected
          it) — never returned, in any configuration. That is how bad data
          reaches state.
        * the payload is **well formed but refused** by ``validator`` — the
          schema model *did* validate it; only the semantic preference said no.
          Whether that is fatal depends on the strength of the check, which only
          the caller knows, so the caller declares it. Default (``False``) is
          fatal: raise once the chain is exhausted. ``accept_last_valid=True``
          is for *advisory* checks — "prefer this, do not require it" — and
          returns the last schema-valid instance after logging a warning. The
          alternative is that plumbing an advisory nudge through this method
          quietly turns it into a hard requirement and a stubborn model can kill
          the node.

        A third failure is *not* reported as either of those: when no level
        could be **called** at all, nothing was answered, so there is no output
        to have an opinion about. That case re-raises the original exception
        instead of ``StructuredOutputError``. The difference is load-bearing —
        ``StructuredOutputError`` is what callers turn into a business fallback
        ("no trends this time"), and an outage dressed up as that fallback is an
        outage the workflow never retries. 07-07's error state and the stateful
        retry machinery exist for precisely the unreachable case.
        """
        from langchain_core.messages import HumanMessage

        from backend.config.models import get_model_config, get_model_id_for_task
        from backend.models.structured import (
            StructuredOutputError,
            degradation_path,
            resolve_structured_mode,
            validate_output,
        )
        from backend.services.fork_isolation import (
            fork_isolation_enabled,
            isolate_retry_corrections,
        )

        provider = get_model_config(get_model_id_for_task(self.task_type)).provider
        conversation = list(messages)
        failures: list[tuple[Any, str]] = []
        unreachable: list[tuple[Any, BaseException]] = []
        answered = False
        last_valid: T | None = None

        import time
        from datetime import UTC, datetime

        from backend.state.attempts import AttemptOutcome, attempt_entry

        def record_attempt(
            level: Any,
            attempt_no: int,
            outcome: AttemptOutcome,
            started_perf: float,
            started_at: str,
            error_class: str = "",
        ) -> None:
            """Append one attempt event; telemetry must never fail the call."""
            try:
                self._current_llm_perf_entries().append(
                    attempt_entry(
                        agent=self.agent_name,
                        task_type=self.task_type.value,
                        level=getattr(level, "value", str(level)),
                        attempt_no=attempt_no,
                        outcome=outcome,
                        duration_ms=(time.perf_counter() - started_perf) * 1000.0,
                        started_at=started_at,
                        error_class=error_class,
                    )
                )
            except Exception as exc:  # pragma: no cover - template: exception class unknown
                logger.debug("attempt entry capture failed: %s", exc)

        for level in degradation_path(resolve_structured_mode(provider)):
            for attempt_no in range(1, max(1, attempts_per_level) + 1):
                attempt_started = time.perf_counter()
                attempt_started_at = datetime.now(UTC).isoformat()
                try:
                    payload = await self._structured_call(
                        level, conversation, output_model, temperature=temperature
                    )
                except Exception as exc:
                    # The level itself is unusable; a retry would fail the same
                    # way, so record it and degrade.
                    record_attempt(
                        level,
                        attempt_no,
                        AttemptOutcome.UNREACHABLE,
                        attempt_started,
                        attempt_started_at,
                        type(exc).__name__,
                    )
                    failures.append((level, f"{type(exc).__name__}: {exc}"))
                    unreachable.append((level, exc))
                    break
                answered = True
                outcome, correction = validate_output(payload, output_model)
                if outcome is None:
                    # Malformed: this one can never be the accepted payload.
                    record_attempt(
                        level,
                        attempt_no,
                        AttemptOutcome.PAYLOAD_REJECTED,
                        attempt_started,
                        attempt_started_at,
                        "SchemaRejection",
                    )
                    failures.append((level, correction or "payload did not validate"))
                else:
                    correction = validator(outcome) if validator is not None else None
                    if correction is None:
                        record_attempt(
                            level,
                            attempt_no,
                            AttemptOutcome.SUCCEEDED,
                            attempt_started,
                            attempt_started_at,
                        )
                        return outcome
                    last_valid = outcome
                    record_attempt(
                        level,
                        attempt_no,
                        AttemptOutcome.SEMANTIC_REJECTED,
                        attempt_started,
                        attempt_started_at,
                        "ValidatorRejection",
                    )
                    failures.append((level, correction))
                logger.info(
                    "%s: %s payload rejected, retrying with the correction",
                    self.agent_name,
                    level.value,
                )
                # P0-A consumer: distinguish "converging" (each rejection has
                # a new correction) from "cycling" (the same correction twice).
                # Log-only: the retry budget still governs behavior; what
                # changes is that an operator can see a stall instead of
                # inferring it from repeated identical lines.
                stall = _retry_stall_signal(failures)
                if stall.stalled:
                    from backend.models.recovery_policy import classify_recovery

                    action = classify_recovery(
                        StructuredOutputError(output_model, failures), stalled=True
                    )
                    logger.warning(
                        "%s: retry loop stalled (reason=%s, fingerprint=%s); "
                        "recovery would be %s — retry budget still governs this run",
                        self.agent_name,
                        stall.reason,
                        stall.evidence.get("fingerprint", ""),
                        action.value,
                    )
                if fork_isolation_enabled():
                    conversation = isolate_retry_corrections(conversation, correction or "")
                else:
                    conversation = [
                        *conversation,
                        HumanMessage(content=f"【纠偏】{correction or ''}"),
                    ]
        if not answered:
            # Nothing was ever answered. Hand the failure back as itself rather
            # than as a verdict on an output that does not exist: the caller's
            # fallback means "asked and got nothing usable", and an outage that
            # borrows that meaning is an outage nobody retries.
            logger.warning(
                "%s: no level of the chain could be called (%s); propagating instead of "
                "degrading to a fallback",
                self.agent_name,
                "; ".join(f"{level.value}: {type(exc).__name__}" for level, exc in unreachable),
            )
            raise unreachable[0][1]
        if accept_last_valid and last_valid is not None:
            logger.warning(
                "%s: %s never satisfied its validator (%d attempt(s)); accepting the last "
                "schema-valid payload because the check is advisory",
                self.agent_name,
                output_model.__name__,
                len(failures),
            )
            return last_valid
        raise StructuredOutputError(output_model, failures)

    async def _structured_call(
        self,
        level: Any,
        messages: list[Any],
        output_model: type[T],
        *,
        temperature: float | None = None,
    ) -> Any:
        """One attempt at one level, returning a payload that is still unchecked.

        Nothing here validates. The schema check and the semantic check live in
        the caller so that every level is held to the identical standard — the
        point of the chain is to change how the text is obtained, never whether
        it is checked.
        """
        from langchain_core.messages import HumanMessage

        from backend.models.structured import StructuredMode, render_schema_instructions

        if level is StructuredMode.NATIVE_SCHEMA:
            runnable = self.model.with_structured_output(output_model, include_raw=True)
            result = await self._llm_ainvoke(messages, runnable=runnable)
            if not isinstance(result, dict):  # pragma: no cover - defensive
                return result
            if result.get("parsing_error"):
                raise ValueError(f"native structured output failed: {result['parsing_error']}")
            return result.get("parsed")

        guided = [*messages, HumanMessage(content=render_schema_instructions(output_model))]
        model_kwargs: dict[str, Any] = {}
        if level is StructuredMode.JSON_OBJECT:
            model_kwargs["response_format"] = {"type": "json_object"}
        if temperature is not None:
            model_kwargs["temperature"] = temperature
        response = await self._llm_ainvoke(guided, model_kwargs=model_kwargs or None)
        return self._parse_json_response(_response_text(response))

    def _reset_llm_perf(self) -> None:
        """Start a fresh llm perf entry accumulation for this context.

        Called at the start of every agent execute(); signature unchanged so
        all 13 call sites keep working. The new list is bound to the current
        asyncio task's context (P0-W1), never to the shared agent instance.
        """
        _llm_perf_var.set([])

    @property
    def prompt_template(self) -> dict[str, str]:
        if self._prompt_template is None:
            self._prompt_template = self._load_prompt()
        return self._prompt_template

    def _load_prompt(self) -> dict[str, str]:
        if not self.prompt_file:
            return {"system": "", "user_template": ""}
        path = Path(__file__).parent.parent / "config" / "prompts" / self.prompt_file
        if path.exists():
            import yaml

            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f)
            return {
                "system": data.get("system", ""),
                "user_template": data.get("user_template", ""),
            }
        return {"system": "", "user_template": ""}

    def _build_system_prompt(self, state: XHSGrowthState, extra_context: str = "") -> str:
        """Deprecated legacy template path — P1b-S4-7 removed all callers.

        Kept as a hard-fail stub so any future (re)introduction of the
        per-agent ``template.replace`` path fails loudly instead of silently
        bypassing the Context Compiler pipeline. Agents compile via
        ``ContextCompiler.compile_prompt`` (consumer-map 收口).
        """
        raise NotImplementedError(
            "BaseAgent._build_system_prompt was removed in P1b-S4-7: "
            "agents must assemble prompts via ContextCompiler.compile_prompt"
        )

    async def _recall_memory(
        self,
        store: BaseStore,
        account_id: str,
        query: str,
        namespace: str,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Deprecated legacy recall path — P1b-S4-7 removed all callers.

        Kept as a hard-fail stub (same rationale as ``_build_system_prompt``):
        recall must go through ``backend.context.retrieval.recall_namespaces``
        so every outcome carries the D6' degradation signal.
        """
        raise NotImplementedError(
            "BaseAgent._recall_memory was removed in P1b-S4-7: "
            "recall must go through backend.context.retrieval.recall_namespaces"
        )

    def _parse_json_response(self, content: str) -> dict[str, Any]:
        """LEGACY（P1d-S4）—— 文本→JSON 的旧解析路径，**不是残留，别删**。

        它同时是 ``_structured_call`` 在 ``PROMPTED`` / ``JSON_OBJECT`` 两档的解析器，
        而 provider 表把 13/15 个 TaskType 判成 ``PROMPTED`` → 它在**生产主路径**上。
        删除前提只有一个：三档只剩 ``NATIVE_SCHEMA``。

        策略已收敛到单一归属地 ``backend.models.json_parsing.parse_json_payload``；
        本方法只负责计时（``parse_ms``）与**哨兵契约**：解析不出来时返回
        ``{"raw_content": content}`` —— 那是一个**合法 dict**，配 ``extra="ignore"``
        的输出模型**什么都拦不住**（S2c 实测），语义检查必须由
        ``_llm_structured(validator=...)`` 承担，不能指望这里报错。
        """
        import time

        # ponytail: record parse wall-clock onto the most recent llm perf entry.
        # Parse (regex repair + bracket fix + json.loads) can dominate when the
        # model returns malformed JSON needing heavy repair. Best-effort: if no
        # entry exists yet, the timing is simply discarded.
        _parse_start = time.perf_counter()
        try:
            return self._parse_json_response_impl(content)
        finally:
            try:
                entries = _llm_perf_var.get()
                if entries:
                    entries[-1]["parse_ms"] = round(
                        (time.perf_counter() - _parse_start) * 1000.0, 3
                    )
            except Exception:
                pass

    def _parse_json_response_impl(self, content: str) -> dict[str, Any]:
        """LEGACY 策略包装 —— 策略住在 ``parse_json_payload``，这里只做哨兵转换。

        两条 warning 的文案逐字保留（排障与既有断言依赖）；外层 ``except`` 也照原样
        保留，因为原实现就是这个形态。
        """
        try:
            parsed = parse_json_payload(content)
        except (json.JSONDecodeError, IndexError) as e:
            logger.warning(f"JSON decode error in {self.agent_name}: {e}")
            return {"raw_content": content}
        if parsed is UNPARSED:
            logger.warning(f"Failed to parse JSON response from {self.agent_name}: {content[:200]}")
            return {"raw_content": content}
        return cast(dict[str, Any], parsed)

    @abstractmethod
    async def execute(self, state: XHSGrowthState, store: BaseStore) -> dict[str, Any]:
        """执行 Agent 核心逻辑，返回状态更新字典"""
        ...

    async def __call__(self, state: XHSGrowthState, *, store: BaseStore) -> dict[str, Any]:
        """LangGraph node entry point.

        Wraps execute() with node-level timing → appends one performance-log
        entry per call. On success, the entries are written to the Event store
        (P1a-S2: telemetry no longer rides the checkpoint, which used to
        re-serialize it on every superstep). Recording is best-effort: a timer
        or storage failure must not break the node (see PRD: 节点级指标).

        On failure we return an error state update (NOT raise) so LangGraph
        merges it and should_plan/orchestrator routers can read retry_count
        to decide stateful retry vs termination. This activates the original
        stateful retry design — see prd ADR-lite (07-07-remove-handle-agent-error-dead-code).
        LangGraph's RetryPolicy (framework-level) only triggers on exceptions;
        by not raising we trade it for stateful cross-super-step retry.
        """
        from backend.agents.nodes._base import _tool_llm_cost, node_perf_entry
        from backend.core.error_handling import handle_agent_error
        from backend.tools.runtime.bridge import tracing_to

        started = _now_iso()
        retries = int(state.get("retry_count", 0) or 0)
        # P0-W1: open a per-execute llm-perf context scope (token reset in the
        # finally below) so entries never survive this call. Set a per-execute
        # tool-LLM-cost accumulator so enrich_with_llm calls made inside tools
        # during execute() can append kind:"llm" entries. Drained + reset below
        # (both paths) so tool-path token cost reaches the Event store and the
        # /analytics/costs reader; the set/reset token isolates per-execute and
        # prevents stale leakage across requests.
        perf_token = _llm_perf_var.set([])
        tool_token = _tool_llm_cost.set([])
        try:
            try:
                # P1c-S3: bind this run's tool-trace destination for the whole
                # execute() — including tasks spawned by gather inside it,
                # which inherit the context. Unbound (e.g. a bare execute()
                # call from a test) simply means no tool events are stored.
                with tracing_to(_tool_event_sink(state)):
                    result = await self.execute(state, store)
            except Exception as e:
                logger.error(f"Agent {self.agent_name} failed: {e}", exc_info=True)
                # Drain tool-path cost captured during execute() BEFORE building
                # the failed entry so it rides the perf log; reset via token.
                perf_entries = self._drain_llm_perf()
                perf_entries.extend(_tool_llm_cost.get() or [])
                # Stateful retry: return error state (not raise) so LangGraph
                # merges it and should_plan/orchestrator routers can read
                # retry_count to retry/terminate. See prd ADR-lite.
                result = handle_agent_error(e, state, agent_name=self.agent_name)
                # Best-effort failed perf entry — now possible because we return
                # (not raise), so the dict reaches the reducer.
                try:
                    entries = [
                        node_perf_entry(
                            self.agent_name,
                            started_at=started,
                            completed_at=_now_iso(),
                            status="failed",
                            error=str(e),
                            retries=retries + 1,
                        )
                    ]
                    entries.extend(perf_entries)
                    await _emit_perf_entries(state, entries)
                except Exception as timer_err:  # best-effort: never break the node
                    logger.debug("perf event emit failed: %s", timer_err)
                return result

            # Drain tool-path cost captured during execute() BEFORE building the
            # success entry so it rides the perf log; reset via token below.
            perf_entries = self._drain_llm_perf()
            perf_entries.extend(_tool_llm_cost.get() or [])
            result["current_agent"] = self.agent_name
            result["error"] = None  # Clear stale error on success
            try:
                # Merge node-level entry with any kind:"llm" entries captured by
                # _llm_ainvoke() during execute() (token/cost per LLM call).
                entries = [
                    node_perf_entry(
                        self.agent_name,
                        started_at=started,
                        completed_at=_now_iso(),
                        status="success",
                        error=None,
                        retries=retries,
                    )
                ]
                entries.extend(perf_entries)
                await _emit_perf_entries(state, entries)
            except Exception as timer_err:  # best-effort: never break the node
                logger.debug("perf event emit failed: %s", timer_err)
            return result
        finally:
            # Always reset via the tokens so a nested/errored execute never
            # leaks stale entries to the next request (drain already happened
            # above).
            _tool_llm_cost.reset(tool_token)
            _llm_perf_var.reset(perf_token)


async def _emit_perf_entries(state: Any, entries: list[dict[str, Any]]) -> None:
    """Write node/llm perf entries to the Event store (P1a-S2).

    Telemetry used to ride the returned state dict under ``performance_log`` so
    the ``_append_list`` reducer could merge it into the checkpoint. The Event
    store replaces that: nodes keep their state updates free of telemetry.
    """
    from backend.state.events import emit_events, resolve_thread_id

    await emit_events(resolve_thread_id(state), entries)


def _now_iso() -> str:
    """UTC ISO8601 timestamp for performance-log entries."""
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat()


def _tool_event_sink(state: Any) -> Any:
    """A trace sink that stores tool events against this run's thread.

    One append per invocation rather than a batch: tool calls are rare and
    already slow, so the extra write costs nothing next to the call, and the
    event lands with ``kind: "tool"`` where the perf log already lives. Both
    layers are best-effort — ``emit_events`` and the gateway's own trace
    wrapper — because telemetry must never break a node (P1a-S2 contract).
    """

    async def _sink(event: Any) -> None:
        from backend.state.events import emit_events, resolve_thread_id

        payload = dict(event)
        thread_id = resolve_thread_id(state)
        # The gateway only knows the thread when the caller passed one; here we
        # always do, and an event that names its own thread is self-describing
        # once it is read back out of the store.
        if not payload.get("thread_id"):
            payload["thread_id"] = thread_id
        await emit_events(thread_id, [payload])

    return _sink
