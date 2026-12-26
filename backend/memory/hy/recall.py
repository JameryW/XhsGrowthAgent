"""hy-memory recall → P1b RetrievalResult 适配器。

把 :meth:`HyMemoryBridge.recall` 的结果包成 Context Compiler 管线的
:class:`RetrievalResult`（``backend.context.models``），使命中/降级信号
（D6'）在 hy 这条召回路径上同样可见：``HIT`` / ``EMPTY`` / ``DEGRADED``
三种 mode 与既有四命名空间一致，调用方（agents）可以并发 gather 后按
同一套逻辑渲染。

与 ``backend.context.retrieval.recall_namespaces`` 的关系：**不混用**。
既有管线只认四个注册命名空间（未知命名空间抛
``UnknownMemoryNamespaceError``），hy-memory 是外部记忆引擎、有自己的
开关与端点，走这条独立适配器；两者在 agent 里以 ``asyncio.gather`` 并发。
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from backend.context.models import (
    ContextItem,
    PromptLayer,
    RetrievalMode,
    RetrievalResult,
    TrustClass,
)
from backend.memory.hy.bridge import HyMemoryBridge, get_hy_memory_bridge

logger = logging.getLogger("xhs_growth.memory.hy.recall")

#: hy 召回使用的伪命名空间（不进既有 NAMESPACE_KEYS，仅作事件面标识）。
HY_NAMESPACE_PREFIX = "hy_"


def hy_namespace(scene: str) -> str:
    """``chat`` → ``"hy_chat"``；``working`` → ``"hy_working"``。"""
    return f"{HY_NAMESPACE_PREFIX}{scene}"


async def recall_hy_memory(
    query: str,
    *,
    account_id: str,
    scene: str = "chat",
    limit: int | None = None,
    thread_id: str = "",
    bridge: HyMemoryBridge | None = None,
) -> RetrievalResult:
    """一次 hy-memory 召回，永远返回带 mode 的 RetrievalResult，永不抛。

    mode 语义（D6'）：
    - ``EMPTY``：功能关闭或确实没命中 —— 正常空态，``error`` 为空；
    - ``HIT``：拿到 ≥1 条记忆；
    - ``DEGRADED``：SDK/client 层出了问题（端点超时、结构异常）——
      携带 ``error`` 摘要，便于观测面把"外部记忆挂了"与"没有记忆"分开。
    """
    bridge = bridge or get_hy_memory_bridge()
    if not bridge.enabled:
        return RetrievalResult(
            namespace=hy_namespace(scene),
            mode=RetrievalMode.EMPTY,
        )
    try:
        items = await bridge.recall(query, account_id=account_id, scene=scene, limit=limit)
    except Exception as exc:  # bridge 自身已吞大部分；这里是双保险
        logger.warning("hy recall degraded (query=%.60s): %s", query, exc)
        return RetrievalResult(
            namespace=hy_namespace(scene),
            mode=RetrievalMode.DEGRADED,
            error=f"{type(exc).__name__}: {exc}",
        )

    if not items:
        # bridge 在 SDK 故障时也返回 []；用 last_error 区分"没命中"与"降级"。
        last_error = bridge.last_error()
        if last_error:
            return RetrievalResult(
                namespace=hy_namespace(scene),
                mode=RetrievalMode.DEGRADED,
                error=last_error,
            )
        return RetrievalResult(namespace=hy_namespace(scene), mode=RetrievalMode.EMPTY)

    context_items = tuple(_to_context_item(item) for item in items)
    return RetrievalResult(
        namespace=hy_namespace(scene),
        layer=PromptLayer.L4_MEMORY,
        items=context_items,
        raw_items=tuple(items),
        mode=RetrievalMode.HIT,
    )


def _to_context_item(item: dict[str, Any]) -> ContextItem:
    """归一化记忆 dict → ContextItem（score 折成 confidence 与 priority）。"""
    score = float(item.get("score") or 0.0)
    # SDK 分数常见区间 0-1；折成 0-100 的 priority 供 rerank 使用。
    return ContextItem(
        body=str(item.get("content") or ""),
        source=f"hy_memory:{item.get('channel') or item.get('scene') or 'chat'}",
        # P1-A: memory derived by an external engine's LLM extraction —
        # relevant by construction, but never presented as verified fact.
        trust_class=TrustClass.MEMORY,
        timestamp=datetime.now(UTC),
        confidence=min(max(score, 0.0), 1.0),
        scope="account",
        priority=int(round(score * 100)),
    )


async def _with_memory_blocks(
    result: RetrievalResult,
    *,
    account_id: str,
    store: Any,
) -> RetrievalResult:
    """Attach opt-in fact-chain blocks to the first recalled item.

    * ``XHS_EVO_MEMORY`` (#100): activated/superseded fact reasoning state.
    * ``XHS_EPIC_MEMORY`` (#96): a bounded local instruction digest of current
      fact leaves.
    """
    from backend.services.instruction_memory import (
        build_instruction_digest,
        epic_memory_enabled,
    )
    from backend.services.memory_chain import (
        evo_memory_enabled,
        load_fact_records,
        reasoning_state_for_records,
    )

    evo_on = evo_memory_enabled()
    epic_on = epic_memory_enabled()
    if (not evo_on and not epic_on) or store is None or not result.items:
        return result
    try:
        records = await load_fact_records(store, account_id)
    except Exception as exc:  # pragma: no cover - store boundary is best-effort
        logger.debug("memory blocks skipped: %s", exc)
        return result
    if not records:
        return result
    blocks: list[str] = []
    if evo_on:
        state = reasoning_state_for_records(records, request_context=(result.namespace,))
        if state.activated or state.masked:
            blocks.append(f"事实链推理态：\n{state.render()}")
    if epic_on:
        digest = build_instruction_digest(records)
        if digest:
            blocks.append(digest)
    if not blocks:
        return result
    items = list(result.items)
    items[0] = items[0].model_copy(update={"body": f"{items[0].body}\n\n" + "\n\n".join(blocks)})
    return result.model_copy(update={"items": tuple(items)})


async def decorate_hy_recall(
    result: RetrievalResult,
    *,
    account_id: str,
    store: Any,
    limit: int = 3,
) -> RetrievalResult:
    """把学到的逐字改稿挂到被召回的画像事实下（台账 #49，零 LLM，开关默认关）。

    hy-memory 返回的是压缩后的事实；运营者在 ``/review`` 里的真实改稿由
    ``backend.services.port`` 学成 old→new 片段。这里只做一件事：当片段
    明确触达某条事实时，把它以「旧→新」的形式补在事实后面，让人格画像
    带着「人是怎么改的」一起进 prompt。

    关闭开关、没有 store、没有 PORT 记忆、没有任何片段命中时都返回**原对象**
    （调用方不必区分「装饰过」与「没装饰」，且关闭时逐字节不变）。
    """
    from backend.services.memory_chain import (
        attach_revision_notes,
        memory_chain_enabled,
        revision_pairs_from_port_spans,
    )
    from backend.services.port import load_port_memory

    if not memory_chain_enabled() or store is None or not result.items:
        return await _with_memory_blocks(result, account_id=account_id, store=store)
    try:
        spans = await load_port_memory(store, account_id)
    except Exception as exc:  # pragma: no cover - store boundary is best-effort
        logger.debug("hy recall decoration skipped: %s", exc)
        return await _with_memory_blocks(result, account_id=account_id, store=store)
    revisions = revision_pairs_from_port_spans(spans)
    if not revisions:
        return await _with_memory_blocks(result, account_id=account_id, store=store)
    bodies = attach_revision_notes([item.body for item in result.items], revisions, limit=limit)
    if bodies == [item.body for item in result.items]:
        return await _with_memory_blocks(result, account_id=account_id, store=store)
    items = tuple(
        item.model_copy(update={"body": body})
        for item, body in zip(result.items, bodies, strict=True)
    )
    return await _with_memory_blocks(
        result.model_copy(update={"items": items}),
        account_id=account_id,
        store=store,
    )


def format_hy_section(results: list[RetrievalResult]) -> str:
    """hy 召回结果 → L4 prompt 文本段（无命中返回空串）。

    与 ``content_strategist._format_memory_context`` 同一形态：调用方把
    返回值拼进 ``memory_context``。降级（DEGRADED）不静默 —— 以一行
    【hy-memory 降级】注明，让模型与运维都能看见外部记忆不在线，
    而不是把"没有记忆"伪装成"记忆说没有"。
    """
    lines: list[str] = []
    for result in results:
        if result.mode is RetrievalMode.HIT and result.items:
            label = "账号记忆画像" if result.namespace == hy_namespace("chat") else "运营经验记忆"
            lines.append(f"{label}（hy-memory）：")
            for item in result.items:
                lines.append(f"- {item.body}")
        elif result.mode is RetrievalMode.DEGRADED:
            lines.append(f"【hy-memory 降级】{result.namespace}: {result.error or 'unknown'}")
    return "\n".join(lines)
