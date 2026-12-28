"""Ripple integration layer — connects Ripple CAS engine to Personal Growth OS workflow.

Ripple provides:
- Content spread prediction (social-media skill)
- PMF validation (pmf-validation skill)
- Simulation reports with phase analysis

This module provides:
1. High-level async functions for agents to call
2. Result parsing and state mapping
3. Integration with the Personal Growth OS state schema

All calls go through RippleService for connection pooling, retry, and fallback.

Ripple answers in a vocabulary of its own, and that answer is *data* rather
than an exception: "the simulation has not finished, here is the job id to
cancel or resume" is not a failure of the call. Those answers are raised as
``DomainOutcome`` — the runtime's channel for them — so they reach the caller
intact. Raising them rather than returning them is what stops the Gateway from
filing the call as a success: a returned ``{"error": ...}`` dict used to be
recorded as ``ok=True``, and a ``RippleTimeoutError`` (a ``TimeoutError``
subclass) used to arrive as a plain gateway timeout with the ``job_id`` — the
only field that makes recovery possible — stripped off.

Ordinary exceptions are *not* caught here. Normalising failures is the
Gateway's job and it has exactly one home (``backend/tools/runtime/gateway.py``);
a second, quieter normaliser in this file is how the two came to disagree.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.services.ripple_service import (
    RippleService,
    RippleTimeoutError,
    RippleUnavailableError,
)
from backend.tools.runtime.models import DomainOutcome

logger = logging.getLogger("xhs_growth.tools.ripple")


async def _get_service() -> RippleService:
    """获取 RippleService 实例并确保健康检查已执行"""
    service = RippleService.get_instance()
    if not service.is_healthy():
        await service.health_check()
    return service


def _reject_degraded(result: dict[str, Any], *, body_key: str) -> dict[str, Any]:
    """Turn the service's designed degraded answer into a domain outcome.

    ``RippleService`` reports "service unavailable" by *succeeding*: it returns
    a fallback body full of zeros next to ``ripple_fallback: True``. Passed
    through as a value, that is indistinguishable from a real prediction —
    ``predict_spread`` handed the caller a zeroed ``ripple_prediction`` and the
    agent read those zeros as a genuine forecast. Saying so as a domain outcome
    makes the degradation a fact the caller branches on, and gives the trace an
    honest ``error_kind`` instead of ``ok=True``.

    The zeroed body is deliberately *not* carried in the payload: callers build
    their own fallback, and copying the same zeros into every payload would be
    noise. The reason and the message — which explain *why* — are.
    """
    if not result.get("ripple_fallback"):
        return result
    logger.warning("Ripple degraded answer (%s): %s", body_key, result.get("ripple_reason", ""))
    raise DomainOutcome(
        "unavailable",
        ripple_reason=str(result.get("ripple_reason", "")),
        ripple_message=str(result.get("ripple_message", "")),
    )


def _local_fallback_prediction(
    *,
    topic: str,
    description: str,
    tags: list[str],
    content_type: str,
) -> dict[str, Any]:
    """Build a deterministic local forecast when Ripple never answered.

    The estimate comes from the same Collect-First prior used elsewhere in the
    workflow; it is deliberately labelled ``local_fallback`` so no downstream
    consumer can mistake it for a simulation result.
    """
    from backend.tools.analysis.collect_first import PostFeatures, forecast_payload

    features = PostFeatures.from_mapping(
        {
            "title": topic,
            "body": description,
            "tags": tags,
            "media_type": "video" if "视频" in content_type else "image",
        }
    )
    payload = forecast_payload(features)
    reads = float(payload.get("predicted_read", 0.0) or 0.0)
    likes = float(payload.get("predicted_like", 0.0) or 0.0)
    collects = float(payload.get("predicted_collect", 0.0) or 0.0)
    comments = float(payload.get("predicted_comment", 0.0) or 0.0)
    engagement_share = (likes + collects + comments) / reads if reads > 0 else 0.0
    return {
        "estimated_reach": round(reads),
        "estimated_likes": round(likes),
        "estimated_collects": round(collects),
        "estimated_comments": round(comments),
        "estimated_engagement": round(likes + collects + comments),
        "viral_probability": round(min(0.95, max(0.0, engagement_share)), 4),
        "collect_first": payload,
        "salvage_status": "local_fallback",
        "local_fallback": True,
    }


def _local_fallback_result(job_id: str, fallback: dict[str, Any]) -> dict[str, Any]:
    """Shape a timeout fallback as a data result for the Gateway.

    Kept out of the ``except`` block so a failure path never returns a literal:
    the Gateway must be able to mark this as an explicit degradation, not as a
    successful simulation.
    """
    return {
        "ripple_job_id": job_id,
        "ripple_prediction": fallback,
        "ripple_salvage": {
            "usable": False,
            "stage": "local_fallback",
            "payload": {},
            "missing_fields": ["estimated_reach", "viral_probability"],
            "fallback": fallback,
        },
    }


async def predict_spread(
    topic: str,
    content_type: str = "图文笔记",
    tags: list[str] | None = None,
    tone: str = "真诚种草",
    description: str = "",
    max_waves: int = 3,
    simulation_horizon: str = "12h",
    ensemble_runs: int = 1,
    max_wait: float = 1800.0,
    thread_id: str | None = None,
    environment: dict[str, Any] | None = None,
    require_live: bool = False,
    allow_local_fallback: bool = False,
) -> dict[str, Any]:
    """Predict spread; optionally return a local forecast after a timeout.

    ``allow_local_fallback`` is opt-in because a local regression is not a
    simulation: callers that need a real answer keep the ``DomainOutcome``
    timeout (and its job id), while the strategist accepts a clearly-labelled
    local estimate instead of stopping the workflow.
    """
    """预测内容传播效果 — 供 ContentStrategist 和 Copywriter 调用

    Args:
        ensemble_runs: 并行模拟次数（≥3 改善 evidence_balance 和 ensemble_stability）
        max_wait: 最大等待时间（秒），传递给 RippleService.submit_and_wait
        thread_id: 关联的工作流线程 ID，用于推送进度事件
        environment: 环境上下文（竞争格局、季节性、平台趋势），提高 input_completeness
        require_live: 要一次**真实**模拟，不允许降级答案（票 5p）。默认 ``False``：
            服务不可用时由 ``_reject_degraded`` 把降级体变成
            ``DomainOutcome("unavailable")``；为 ``True`` 时服务层直接抛
            ``RippleUnavailableError``，同样落到这个领域判决上 —— 两条路都不会
            把"没跑到"答成一个看起来像预测的值。

    Returns:
        - ripple_job_id: 模拟任务 ID
        - ripple_prediction: 预测数据

    Raises:
        DomainOutcome: ``timeout``（携带 ripple_job_id / max_wait）或
            ``unavailable``（服务降级 / 不允许降级时不可用）
    """
    if tags is None:
        tags = []
    service = await _get_service()
    try:
        result = await service.predict_spread(
            topic=topic,
            content_type=content_type,
            tags=tags,
            tone=tone,
            description=description,
            max_waves=max_waves,
            simulation_horizon=simulation_horizon,
            ensemble_runs=ensemble_runs,
            max_wait=max_wait,
            thread_id=thread_id,
            environment=environment,
            use_fallback=not require_live,
        )
    except RippleTimeoutError as exc:
        # The simulation is still running server-side. Before surfacing a
        # timeout, try one non-blocking artifact read: a stage-complete partial
        # result is still useful to the strategist, and the salvage contract
        # makes missing fields explicit instead of pretending they are zeros.
        salvaged = None
        try:
            partial = await service.get_result(exc.job_id)
            from backend.services.temporal_contracts import salvage_timed_out_payload

            candidate = salvage_timed_out_payload(partial)
            if candidate.usable:
                salvaged = {
                    "ripple_job_id": exc.job_id,
                    "ripple_prediction": {
                        **candidate.payload,
                        "salvage_status": "partial",
                    },
                    "ripple_salvage": candidate.as_dict(),
                }
        except Exception:
            logger.debug("Ripple timeout salvage failed for %s", exc.job_id, exc_info=True)
        if salvaged is not None:
            return salvaged
        if allow_local_fallback:
            fallback = _local_fallback_prediction(
                topic=topic,
                description=description,
                tags=tags,
                content_type=content_type,
            )
            return _local_fallback_result(exc.job_id, fallback)
        # Nothing usable yet: carry the job id so cancel/resume can start from
        # it, and let the caller own the fallback.
        raise DomainOutcome("timeout", ripple_job_id=exc.job_id, max_wait=exc.max_wait) from exc
    except RippleUnavailableError as exc:
        # ``require_live`` asked for a real simulation and there was none. This
        # branch exists so the failure arrives in the *same* vocabulary as the
        # degraded one above — a caller branches once, not twice.
        raise DomainOutcome(
            "unavailable",
            ripple_reason=exc.reason,
            ripple_message=exc.message,
        ) from exc
    prediction = _reject_degraded(result, body_key="ripple_prediction")
    # OranSim-style Collect-First forecast rides with the prediction body so the
    # strategist prompt and the candidate selector read one canonical ranking
    # signal.  This belongs in the tool layer: agents must not import tools
    # directly (see tests/unit/tools/runtime/test_audit.py), and a forecast
    # failure must never lose Ripple's own answer.
    try:
        from backend.tools.analysis.collect_first import (
            PostFeatures,
            forecast_payload,
            paired_feature_substitution,
        )

        features = PostFeatures.from_mapping(
            {
                "title": topic,
                "body": description,
                "tags": tags,
            }
        )
        prediction = {**prediction, "collect_first": forecast_payload(features)}
        # Paired counterfactuals are a local, deterministic read on the one
        # lever this layer actually owns: publish timing and note format.  The
        # Ripple service has already answered for the real candidate; these
        # variants only say which sibling is better under the same prior.
        counterfactuals = paired_feature_substitution(
            features,
            (
                {"variant": "morning_08", "posted_hour": 8},
                {"variant": "noon_12", "posted_hour": 12},
                {"variant": "evening_20", "posted_hour": 20},
                {"variant": "video_format", "media_type": "video"},
            ),
            seed=42,
        )
        prediction["collect_first"]["paired_variants"] = [
            {
                "variant": item.variant,
                "rank": item.rank,
                "delta_collect": round(item.delta_collect, 2),
                "predicted_collect": round(item.forecast.collect, 2),
            }
            for item in counterfactuals
        ]
    except Exception:
        logger.debug("collect-first forecast skipped", exc_info=True)
    return prediction


async def validate_pmf(
    product_name: str,
    category: str,
    description: str,
    differentiators: list[str] | None = None,
    max_waves: int = 3,
    simulation_horizon: str = "12h",
    ensemble_runs: int = 1,
    max_wait: float = 1800.0,
    thread_id: str | None = None,
    require_live: bool = False,
) -> dict[str, Any]:
    """验证产品市场契合度 — 供 ContentStrategist 调用

    Args:
        max_wait: 最大等待时间（秒），传递给 RippleService.submit_and_wait
        thread_id: 关联的工作流线程 ID，用于推送进度事件
        require_live: 同 ``predict_spread`` —— 不允许降级答案（票 5p）。

    Returns:
        - ripple_job_id: 模拟任务 ID
        - ripple_pmf: PMF 验证结果（pmf_score, risk_factors 等）

    Raises:
        DomainOutcome: ``timeout``（携带 ripple_job_id / max_wait）或
            ``unavailable``（服务降级 / 不允许降级时不可用）
    """
    if differentiators is None:
        differentiators = []
    service = await _get_service()
    try:
        result = await service.validate_pmf(
            product_name=product_name,
            category=category,
            description=description,
            differentiators=differentiators,
            max_waves=max_waves,
            simulation_horizon=simulation_horizon,
            ensemble_runs=ensemble_runs,
            max_wait=max_wait,
            thread_id=thread_id,
            use_fallback=not require_live,
        )
    except RippleTimeoutError as exc:
        raise DomainOutcome("timeout", ripple_job_id=exc.job_id, max_wait=exc.max_wait) from exc
    except RippleUnavailableError as exc:
        raise DomainOutcome(
            "unavailable",
            ripple_reason=exc.reason,
            ripple_message=exc.message,
        ) from exc
    return _reject_degraded(result, body_key="ripple_pmf")


async def get_report(job_id: str) -> dict[str, Any]:
    """生成模拟报告

    No ``except``. A failed call is not a report, and answering it with
    ``{"error": ...}`` is what made the Gateway file the call as ``ok=True`` —
    the caller then needed a second, out-of-band protocol
    (``if "error" in report``) to learn the thing the trace had just claimed
    did not happen. The service raises now, and normalising belongs to the
    Gateway alone (see the module docstring).
    """
    service = await _get_service()
    return await service.get_report(job_id)
