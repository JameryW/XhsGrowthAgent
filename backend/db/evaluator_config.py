"""Evaluator grader weights + training samples — learnable config storage.

Stores the RQGM agent-as-a-judge panel weights and decision thresholds so they
can be tuned per-account and eventually trained from real engagement feedback
(true co-evolution). Distinct from `system_config` (which holds global secrets
/ env-overrides): weights are learnable scalar parameters, not secrets.

Tables:
- `evaluator_config`: weight_key / account_id (empty string=global default) / value
- `evaluator_samples`: training samples — (dimensions, decision, engagement)
  collected from each evaluation + post-publish feedback, for future finetuning.

``account_id == ""`` means the global default; per-account rows override it.
PostgreSQL primary-key columns cannot be NULL, so an empty-string sentinel is
used rather than the previously documented-but-unwritable NULL scope.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Final

from backend.db.pool import get_pool, is_pool_ready

logger = logging.getLogger("xhs_growth.db.evaluator_config")

# ── Default weights — mirror backend/agents/evaluator.py module constants ──
# Kept here so the DB layer is the single source of truth for defaults; the
# evaluator falls back to these when no DB row exists.

DEFAULT_DIMENSION_WEIGHTS: dict[str, float] = {
    "copywriting": 0.18,
    "visual": 0.13,
    "compliance": 0.14,
    "reach": 0.13,
    "audience": 0.13,
    "ai_taste": 0.08,
    "image_quality": 0.07,
    "commercial_tone": 0.05,
    # 利他性：内容对读者的实际帮助（可执行建议、非纯自夸/硬广）
    "altruism": 0.09,
}

# The dimensional panel before altruism was introduced.  Existing deployments
# may have saved a full set of these eight weights summing to 1.0; loading them
# over the new defaults would otherwise add altruism=0.09 and make the total
# 1.09.  Keep the compatibility rule narrow so partial user overrides retain
# their historical behavior.
_LEGACY_WEIGHTED_DIMENSIONS: frozenset[str] = frozenset(
    {
        "copywriting",
        "visual",
        "compliance",
        "reach",
        "audience",
        "ai_taste",
        "image_quality",
        "commercial_tone",
    }
)
DEFAULT_PASS_THRESHOLD = 70.0
DEFAULT_REJECT_THRESHOLD = 50.0
DEFAULT_BIAS_PENALTY_THRESHOLD = 60.0
DEFAULT_BIAS_PENALTY = 5.0

# Flat key map — every tunable scalar the evaluator reads, with its default.
DEFAULT_WEIGHTS: dict[str, float] = {
    **{f"weight.{k}": v for k, v in DEFAULT_DIMENSION_WEIGHTS.items()},
    "threshold.pass": DEFAULT_PASS_THRESHOLD,
    "threshold.reject": DEFAULT_REJECT_THRESHOLD,
    "bias.penalty_threshold": DEFAULT_BIAS_PENALTY_THRESHOLD,
    "bias.penalty": DEFAULT_BIAS_PENALTY,
}


@dataclass
class EvaluatorWeights:
    """Resolved grader weights for one account (defaults overridden by DB rows).

    `dimension_weights` excludes bias_check (handled via penalty, not weighted avg),
    matching `_DIMENSION_WEIGHTS` in evaluator.py.
    """

    dimension_weights: dict[str, float] = field(
        default_factory=lambda: dict(DEFAULT_DIMENSION_WEIGHTS)
    )
    pass_threshold: float = DEFAULT_PASS_THRESHOLD
    reject_threshold: float = DEFAULT_REJECT_THRESHOLD
    bias_penalty_threshold: float = DEFAULT_BIAS_PENALTY_THRESHOLD
    bias_penalty: float = DEFAULT_BIAS_PENALTY

    @property
    def required_dimensions(self) -> list[str]:
        return list(self.dimension_weights.keys()) + ["bias_check"]


# ── Table creation ──

_CREATE_CONFIG_SQL = """
CREATE TABLE IF NOT EXISTS evaluator_config (
    weight_key   TEXT NOT NULL,
    account_id   TEXT NOT NULL DEFAULT '',
    weight_value DOUBLE PRECISION NOT NULL,
    updated_at   TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (weight_key, account_id)
);
"""

# Safe for old installations: the original primary key already made NULL
# impossible in normal Postgres tables, but this also repairs any hand-migrated
# nullable variant before the empty-string scope is queried/written.
_MIGRATE_GLOBAL_SCOPE_SQL = "UPDATE evaluator_config SET account_id = '' WHERE account_id IS NULL"

_CREATE_SAMPLES_SQL = """
CREATE TABLE IF NOT EXISTS evaluator_samples (
    id               SERIAL PRIMARY KEY,
    account_id       TEXT,
    thread_id        TEXT NOT NULL,
    dimensions       JSONB NOT NULL,
    overall_score    DOUBLE PRECISION NOT NULL,
    decision         TEXT NOT NULL,
    label_source     TEXT NOT NULL,
    engagement       JSONB,
    content_snapshot JSONB,
    platform_post_id TEXT,
    created_at       TEXT NOT NULL DEFAULT ''
);
"""

# Idempotent column add for tables created before content_snapshot existed.
# CREATE TABLE IF NOT EXISTS won't add columns to an existing table, so ALTER
# handles upgrades. Safe on new tables (column already present → no-op).
_ADD_SNAPSHOT_COL_SQL = (
    "ALTER TABLE evaluator_samples ADD COLUMN IF NOT EXISTS content_snapshot JSONB"
)

# Which platform post a sample judged (P3-S2). Nullable on purpose: every
# sample written before its run published — and every free-mode sample, which
# carries a synthetic ``free:<draft_id>`` thread key instead of a real note —
# keeps NULL and stays readable.
_ADD_PLATFORM_ID_COL_SQL = (
    "ALTER TABLE evaluator_samples ADD COLUMN IF NOT EXISTS platform_post_id TEXT"
)

_CREATE_SAMPLES_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_evaluator_samples_account
    ON evaluator_samples (account_id, created_at);
"""

_CREATE_EPOCHS_SQL = """
CREATE TABLE IF NOT EXISTS evaluator_prompt_epochs (
    epoch_id      SERIAL PRIMARY KEY,
    bias_severity TEXT NOT NULL DEFAULT 'standard',
    note          TEXT NOT NULL DEFAULT '',
    active        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at    TEXT NOT NULL DEFAULT ''
);
"""


async def ensure_tables() -> None:
    """Create evaluator_config + evaluator_samples + epochs tables if absent."""
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(_CREATE_CONFIG_SQL)
        await conn.execute(_MIGRATE_GLOBAL_SCOPE_SQL)
        await conn.execute(_CREATE_SAMPLES_SQL)
        await conn.execute(_ADD_SNAPSHOT_COL_SQL)  # upgrade pre-existing tables
        await conn.execute(_ADD_PLATFORM_ID_COL_SQL)
        await conn.execute(_CREATE_SAMPLES_INDEX_SQL)
        await conn.execute(_CREATE_EPOCHS_SQL)
        await _ensure_default_epoch(conn)
    logger.info("evaluator_config + evaluator_samples + epochs tables ensured")


async def _ensure_default_epoch(conn: Any) -> None:
    """Seed a default active epoch if none exists (epoch-1 behavior)."""
    from psycopg.rows import dict_row

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            "SELECT epoch_id FROM evaluator_prompt_epochs WHERE active = TRUE LIMIT 1"
        )
        if await cur.fetchone():
            return
        await cur.execute(
            "INSERT INTO evaluator_prompt_epochs (bias_severity, note, active, created_at) "
            "VALUES (%s, %s, TRUE, %s)",
            ("standard", "epoch-1 default prompt behavior", datetime.now(UTC).isoformat()),
        )


# ── Weight CRUD ──


async def load_weights(account_id: str | None = None) -> EvaluatorWeights:
    """Load resolved weights: global defaults overridden by global DB rows,
    then by per-account DB rows. Returns defaults if no rows / DB unavailable.

    ponytail: per-key COALESCE — global row wins over default, account row wins
    over global. No cross-key transactionality needed (weights are advisory).
    """
    weights = EvaluatorWeights()
    overrides = await _fetch_overrides(account_id)
    if not overrides:
        return weights

    for key, val in overrides.items():
        _apply_override(weights, key, val)
    _normalize_legacy_weight_panel(weights, overrides)
    return weights


async def _fetch_overrides(account_id: str | None) -> dict[str, float]:
    """Fetch global + per-account overrides, account winning on key clash."""
    from psycopg.rows import dict_row

    pool = get_pool()
    scope_id = (account_id or "").strip()
    rows: dict[str, float] = {}
    try:
        async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            # Global empty-string scope first, then account-specific rows.  The
            # explicit ORDER BY makes the override rule deterministic.
            await cur.execute(
                "SELECT weight_key, weight_value FROM evaluator_config "
                "WHERE account_id = '' OR account_id = %s "
                "ORDER BY CASE WHEN account_id = '' THEN 0 ELSE 1 END",
                (scope_id,),
            )
            for r in await cur.fetchall():
                rows[r["weight_key"]] = float(r["weight_value"])
    except Exception as e:
        logger.warning(
            "load_weights DB fetch failed, using defaults: %s: %s",
            type(e).__name__,
            e,
        )
        return {}
    return rows


def _apply_override(w: EvaluatorWeights, key: str, val: float) -> None:
    if key.startswith("weight."):
        dim = key.removeprefix("weight.")
        if dim in w.dimension_weights:
            w.dimension_weights[dim] = val
    elif key == "threshold.pass":
        w.pass_threshold = val
    elif key == "threshold.reject":
        w.reject_threshold = val
    elif key == "bias.penalty_threshold":
        w.bias_penalty_threshold = val
    elif key == "bias.penalty":
        w.bias_penalty = val


def _normalize_legacy_weight_panel(weights: EvaluatorWeights, overrides: dict[str, float]) -> None:
    """Scale a complete pre-altruism saved panel to keep its sum at 1.0.

    Only a complete legacy panel triggers this migration.  A single custom
    override has always been interpreted literally and is intentionally not
    changed here.
    """
    overridden_dims = {
        key.removeprefix("weight.") for key in overrides if key.startswith("weight.")
    }
    if "altruism" in overridden_dims or not _LEGACY_WEIGHTED_DIMENSIONS.issubset(overridden_dims):
        return
    total = sum(float(v) for v in weights.dimension_weights.values())
    if total <= 0 or abs(total - 1.0) < 1e-9:
        return
    for name in weights.dimension_weights:
        weights.dimension_weights[name] = float(weights.dimension_weights[name]) / total


async def set_weight(key: str, value: float, account_id: str | None = None) -> None:
    """Upsert one weight override. Validates key against DEFAULT_WEIGHTS."""
    if key not in DEFAULT_WEIGHTS:
        raise ValueError(f"unknown evaluator weight key: {key}")
    scope_id = (account_id or "").strip()
    now = datetime.now(UTC).isoformat()
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO evaluator_config (weight_key, account_id, weight_value, updated_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (weight_key, account_id) DO UPDATE SET weight_value = EXCLUDED.weight_value,
                updated_at = EXCLUDED.updated_at
            """,
            (key, value, scope_id, now),
        )


async def _set_weights_batch(items: list[tuple[str, float]], account_id: str | None = None) -> None:
    """Upsert multiple weight overrides in one connection/round-trip.

    Each item is ``(key, value)``. Validates every key against DEFAULT_WEIGHTS
    (same contract as :func:`set_weight`) before writing, so a bad key fails the
    whole batch rather than leaving a partial write. Used by :func:`train_weights`
    to write the fitted dimension weights + thresholds as a single ``executemany``
    instead of N serial ``set_weight`` calls (each of which acquired its own
    pool connection).
    """
    if not items:
        return
    for key, _ in items:
        if key not in DEFAULT_WEIGHTS:
            raise ValueError(f"unknown evaluator weight key: {key}")
    scope_id = (account_id or "").strip()
    now = datetime.now(UTC).isoformat()
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.executemany(
            """
            INSERT INTO evaluator_config (weight_key, account_id, weight_value, updated_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (weight_key, account_id) DO UPDATE SET weight_value = EXCLUDED.weight_value,
                updated_at = EXCLUDED.updated_at
            """,
            [(key, value, scope_id, now) for key, value in items],
        )


async def list_weights(account_id: str | None = None) -> list[dict[str, Any]]:
    """List all effective weights (default + override resolved) for inspection/UI."""
    resolved = await load_weights(account_id)
    flat = {
        **{f"weight.{k}": v for k, v in resolved.dimension_weights.items()},
        "threshold.pass": resolved.pass_threshold,
        "threshold.reject": resolved.reject_threshold,
        "bias.penalty_threshold": resolved.bias_penalty_threshold,
        "bias.penalty": resolved.bias_penalty,
    }
    return [
        {"weight_key": k, "value": v, "is_default": v == DEFAULT_WEIGHTS.get(k)}
        for k, v in flat.items()
    ]


# ── Training samples ──


@dataclass
class EvaluatorSample:
    """One training sample: evaluator judgment on content + optional real label."""

    account_id: str | None
    thread_id: str
    dimensions: list[dict[str, Any]]  # DimensionScore list
    overall_score: float
    decision: str
    label_source: str  # "evaluator" | "engagement" | "human_review"
    engagement: dict[str, Any] | None = None  # post-publish real metrics (weak label)
    # Compact snapshot of the evaluated content (title/body/hashtags/cta/tone/
    # visual prompts) — makes finetune training data self-contained so the SFT
    # record's input can show what was judged. None for legacy samples.
    content_snapshot: dict[str, Any] | None = None
    created_at: str = ""


async def insert_sample(sample: EvaluatorSample) -> int:
    """Persist a training sample. Non-blocking on failure (caller swallows)."""
    pool = get_pool()
    now = sample.created_at or datetime.now(UTC).isoformat()
    from psycopg.rows import dict_row

    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            """
                INSERT INTO evaluator_samples
                    (account_id, thread_id, dimensions, overall_score, decision,
                     label_source, engagement, content_snapshot, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
            (
                sample.account_id,
                sample.thread_id,
                json.dumps(sample.dimensions),
                sample.overall_score,
                sample.decision,
                sample.label_source,
                json.dumps(sample.engagement) if sample.engagement else None,
                json.dumps(sample.content_snapshot) if sample.content_snapshot else None,
                now,
            ),
        )
        row = await cur.fetchone()
        return int(row["id"]) if row else -1


async def fetch_latest_evaluator_decisions(thread_ids: list[str]) -> dict[str, str]:
    """Latest evaluator decision per thread (rehearsal pairing input).

    Returns an empty mapping when Postgres is unavailable; the caller reports
    "insufficient evidence" rather than inventing decisions.
    """
    ids = [str(thread_id) for thread_id in thread_ids if str(thread_id)]
    if not ids or not is_pool_ready():
        return {}
    from psycopg.rows import dict_row

    try:
        pool = get_pool()
        async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """SELECT DISTINCT ON (thread_id) thread_id, decision
                   FROM evaluator_samples
                   WHERE thread_id = ANY(%s) AND label_source = 'evaluator'
                   ORDER BY thread_id, created_at DESC""",
                (ids,),
            )
            rows = await cur.fetchall()
    except Exception as exc:
        logger.warning("evaluator decisions read failed: %s", exc)
        return {}
    return {
        str(row.get("thread_id")): str(row.get("decision") or "")
        for row in rows
        if row.get("thread_id")
    }


async def export_samples(account_id: str | None = None, limit: int = 1000) -> list[dict[str, Any]]:
    """Export samples as flat dicts for jsonl training format."""
    from psycopg.rows import dict_row

    pool = get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        if account_id:
            await cur.execute(
                "SELECT * FROM evaluator_samples WHERE account_id = %s "
                "ORDER BY created_at DESC LIMIT %s",
                (account_id, limit),
            )
        else:
            await cur.execute(
                "SELECT * FROM evaluator_samples ORDER BY created_at DESC LIMIT %s",
                (limit,),
            )
        return list(await cur.fetchall())


async def fetch_trend(account_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    """Fetch the newest samples, returned in ascending time order for charts.

    Returns minimal fields (created_at, overall_score, decision, dimensions,
    account_id) so the frontend can plot an overall-score timeline +
    per-dimension trends.  Selecting DESC then reversing avoids the old
    ``ORDER BY created_at ASC LIMIT N`` trap that dropped the latest points
    once the table grew past the limit.
    """
    from psycopg.rows import dict_row

    limit = max(1, min(int(limit or 100), 500))
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        if account_id:
            await cur.execute(
                """
                SELECT created_at, overall_score, decision, dimensions, account_id
                FROM evaluator_samples
                WHERE account_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (account_id, limit),
            )
        else:
            await cur.execute(
                """
                SELECT created_at, overall_score, decision, dimensions, account_id
                FROM evaluator_samples
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (limit,),
            )
        rows = list(await cur.fetchall())
    # Newest-first from SQL → ascending for the chart.
    rows.reverse()
    for row in rows:
        row.setdefault("source", "evaluator_sample")
        if "status" not in row:
            row["status"] = "ready"
        if "degraded" not in row:
            row["degraded"] = False
    return rows


# ── Attaching real platform metrics (the online reward) ──

#: The label a sample carries once its ``engagement`` column holds real platform
#: metrics.  Declared once because **two** writers attach such metrics —
#: ``backfill_engagement`` (selected by thread) and
#: ``backfill_engagement_for_posts`` (selected by platform post, driven by the
#: creator-stats import) — and a row whose payload has been filled must not keep
#: claiming the evaluator's own judgment as the source of its label.
#: ``tests/unit/db/test_weak_label_contract.py`` pins both writers.
ENGAGEMENT_LABEL_SOURCE: Final[str] = "engagement"

#: The single statement body every attach path shares.  Which columns are set,
#: and to what, is therefore decided in exactly one place: the two writers may
#: differ in *which rows* they pick, never in *what they write*.
_ATTACH_WEAK_LABEL_SQL = f"engagement = %s, label_source = '{ENGAGEMENT_LABEL_SOURCE}'"


async def backfill_engagement(thread_id: str, engagement: dict[str, Any]) -> int:
    """Attach real post-publish engagement onto the most recent sample for a thread.

    Called from analyst_node after publish — attaches the weak label (real likes/
    comments/collects) to the evaluator's original judgment sample. Returns rows
    updated (0 if no sample / DB unavailable).

    Also rewrites ``label_source`` (see :data:`ENGAGEMENT_LABEL_SOURCE`): once
    the payload is the platform's numbers, the evaluator's own judgment is no
    longer what the row's label came from.  The free-mode analytics route calls
    this function too, so it inherits the same correction; the creator-stats
    import reaches the same kind of row through
    :func:`backfill_engagement_for_posts` instead.

    ponytail: UPDATE latest-by-thread; one thread may have multiple revisions,
    we label the most recent judgment. Non-blocking on DB failure.
    """
    pool = get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            f"""
            UPDATE evaluator_samples
            SET {_ATTACH_WEAK_LABEL_SQL}
            WHERE id = (
                SELECT id FROM evaluator_samples
                WHERE thread_id = %s ORDER BY created_at DESC LIMIT 1
            )
            """,
            (json.dumps(engagement), thread_id),
        )
        return cur.rowcount


async def record_publish_identity(thread_id: str, platform_post_id: str) -> int:
    """Record which platform post this thread's most recent sample judged.

    Called from the publisher node — the one place that holds both the
    workflow thread and the published platform id at the same moment (the
    evaluator gate runs before the publisher, so the sample already exists).
    This is what turns the link from a request-time projection into a stored
    fact: the sync-time weak-label backfill can then join imported notes to
    samples on ``platform_post_id`` instead of replaying checkpoints.

    ``platform_post_id`` must already be normalized by the caller
    (``backend.services.publish_identity``) — an empty value is a no-op, so a
    dry run or a failed publish writes nothing. Returns rows updated (0 when
    there is no sample for the thread). Non-blocking on DB failure.
    """
    if not platform_post_id:
        return 0
    pool = get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            UPDATE evaluator_samples
            SET platform_post_id = %s
            WHERE id = (
                SELECT id FROM evaluator_samples
                WHERE thread_id = %s ORDER BY created_at DESC LIMIT 1
            )
            """,
            (platform_post_id, thread_id),
        )
        return cur.rowcount


async def backfill_engagement_for_posts(
    engagement_by_post_id: Mapping[str, Mapping[str, Any]],
) -> int:
    """Attach real metrics to every sample that judged one of these platform posts.

    This is the producer the weak-label seam was missing.  ``analyst`` reads
    metrics out of a publish-time ``publish_result``, which carries identity and
    status only — so ``engagement`` stayed NULL on every row and ``maybe_evolve``
    never left ``below threshold``.  A creator-stats import knows both the post
    id and the real counts for it, and the publisher node has already stored
    which post each thread judged (:func:`record_publish_identity`), so the join
    needs no checkpoint replay.

    Keys must already be normalized (``backend.services.publish_identity``) and
    blank keys are dropped — the value is a weak-label payload, i.e. the keys in
    :data:`WEAK_LABEL_METRIC_KEYS`.  Returns the total number of rows updated,
    which is deliberately *not* the number of posts passed in: a post nobody
    judged updates nothing, and callers that fire an evolution check should look
    at this number rather than at the size of the mapping.  Non-blocking on DB
    failure.

    A post judged by more than one sample updates all of them — the label is a
    fact about the post, not about one revision of the judgment.
    """
    pairs = [
        (post_id, dict(labels))
        for post_id, labels in engagement_by_post_id.items()
        if post_id and labels
    ]
    if not pairs:
        return 0
    pool = get_pool()
    updated = 0
    async with pool.connection() as conn, conn.transaction():
        for platform_post_id, labels in pairs:
            cur = await conn.execute(
                f"""
                UPDATE evaluator_samples
                SET {_ATTACH_WEAK_LABEL_SQL}
                WHERE platform_post_id = %s
                """,
                (json.dumps(labels), platform_post_id),
            )
            updated += int(cur.rowcount or 0)
    return updated


# ── Online weight training (statistical fit, no GPU) ──


# Dimensions that participate in the weighted average (bias_check handled via penalty).
WEIGHTED_DIMENSIONS = list(DEFAULT_DIMENSION_WEIGHTS.keys())

# Min samples with engagement labels before training kicks in.
MIN_TRAIN_SAMPLES = 10


@dataclass
class TrainingReport:
    """Result of a weight-training run — returned for inspection / dry-run."""

    account_id: str | None
    n_samples: int
    fitted_weights: dict[str, float]
    pass_threshold: float
    reject_threshold: float
    r_squared: float
    applied: bool = False
    note: str = ""


# ── The weak-label contract, declared once ──

#: The engagement payload the weak-label path has to receive.  ``_engagement_rate``
#: below reads exactly these keys (``views`` as the denominator, the rest as the
#: numerator), so one tuple keeps the requirement and the formula from drifting
#: apart.  ``tests/unit/db/test_weak_label_contract.py`` pins both ends.
#:
#: **Where the payload comes from.**  Two writers attach it, and they differ only
#: in *which rows* they pick — they share ``_ATTACH_WEAK_LABEL_SQL`` for *what*
#: they write: ``backfill_engagement`` (by thread, reached from ``analyst`` and
#: from the free-mode analytics route) and ``backfill_engagement_for_posts`` (by
#: platform post, reached from the creator-stats import).  The import is the only
#: producer that knows the real numbers: ``analyst`` reads them out of a
#: publish-time ``publish_result``, which carries identity and status only, so
#: that path contributes nothing.  ``agents/publisher.py`` still never mentions a
#: metric key, and that is no longer a gap — see the note below.
#:
#: The committed contract, the write conditions and the evolution gate are written
#: down in ``docs/outcome-learning.md``, whose claims are recomputed by
#: ``tests/unit/scripts/test_outcome_learning_claims.py``.
WEAK_LABEL_METRIC_KEYS: Final[tuple[str, ...]] = (
    "views",
    "likes",
    "collects",
    "comments",
    "shares",
)


def build_weak_label(payload: Mapping[str, Any] | None) -> dict[str, Any]:
    """Select the weak-label metrics a payload actually carries.

    Only keys that are present are returned, so an empty result is a statement
    about the *producer* rather than about the caller: empty means the payload
    carried none of :data:`WEAK_LABEL_METRIC_KEYS`.  That is the state the
    publish path is in today, and the reason a sample's ``engagement`` stays
    NULL.  Kept next to the formula that consumes it so the two cannot be edited
    apart.
    """
    if not payload:
        return {}
    return {key: payload[key] for key in WEAK_LABEL_METRIC_KEYS if key in payload}


def _engagement_rate(engagement: dict[str, Any] | None) -> float | None:
    """engagement_rate = (likes+collects+comments+shares) / views. None if no views."""
    if not engagement:
        return None
    views = float(engagement.get("views") or 0)
    if views <= 0:
        return None
    total = (
        float(engagement.get("likes") or 0)
        + float(engagement.get("collects") or 0)
        + float(engagement.get("comments") or 0)
        + float(engagement.get("shares") or 0)
    )
    return total / views


def _dim_score(dimensions: list[dict[str, Any]], name: str) -> float:
    """Extract one dimension's score (0-100) from a sample's dimensions list."""
    for d in dimensions:
        if isinstance(d, dict) and d.get("dimension") == name:
            try:
                return float(d.get("score") or 70.0)
            except (TypeError, ValueError):
                return 70.0
    return 70.0


def fit_weights(samples: list[dict[str, Any]]) -> TrainingReport:
    """Fit dimension weights from labeled samples via normalized linear regression.

    Signal: engagement_rate (weak label) ~ sum(dim_score * weight).
    Algorithm: ordinary least squares on standardized features, then take |coef|,
    normalize to sum=1. Thresholds tuned from decision/engagement confusion.

    ponytail: statistical heuristic, not deep learning — needs no GPU, gives a
    data-driven starting point that beats hardcoded defaults once samples accrue.
    Falls back to defaults when samples are too few or degenerate.
    """
    import numpy as np

    # Build (X, y) from samples that have an engagement label.
    rows: list[tuple[list[float], float]] = []
    for s in samples:
        rate = _engagement_rate(s.get("engagement"))
        if rate is None:
            continue
        dims = s.get("dimensions") or []
        feats = [_dim_score(dims, name) / 100.0 for name in WEIGHTED_DIMENSIONS]
        rows.append((feats, rate))

    n = len(rows)
    if n < MIN_TRAIN_SAMPLES:
        return TrainingReport(
            account_id=None,
            n_samples=n,
            fitted_weights=dict(DEFAULT_DIMENSION_WEIGHTS),
            pass_threshold=DEFAULT_PASS_THRESHOLD,
            reject_threshold=DEFAULT_REJECT_THRESHOLD,
            r_squared=0.0,
            note=f"only {n} labeled samples (< {MIN_TRAIN_SAMPLES}), keeping defaults",
        )

    X = np.array([r[0] for r in rows])  # noqa: N806  # (n, 5) numpy convention
    y = np.array([r[1] for r in rows])  # (n,)

    # Standardize features for comparable coefficients.
    x_mean = X.mean(axis=0)
    x_std = X.std(axis=0)
    x_std_safe = np.where(x_std == 0, 1.0, x_std)
    Xz = (X - x_mean) / x_std_safe  # noqa: N806

    # OLS: coefs = (Xz^T Xz)^-1 Xz^T y, with intercept via centering y.
    y_mean = y.mean()
    yc = y - y_mean
    try:
        coefs = np.linalg.lstsq(Xz, yc, rcond=None)[0]  # (5,)
    except np.linalg.LinAlgError:
        return TrainingReport(
            account_id=None,
            n_samples=n,
            fitted_weights=dict(DEFAULT_DIMENSION_WEIGHTS),
            pass_threshold=DEFAULT_PASS_THRESHOLD,
            reject_threshold=DEFAULT_REJECT_THRESHOLD,
            r_squared=0.0,
            note="least-squares failed (degenerate matrix), keeping defaults",
        )

    # R² on the fit.
    pred = Xz @ coefs + y_mean
    ss_res = float(np.sum((y - pred) ** 2))
    ss_tot = float(np.sum(yc**2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0

    # Weights = |coef| normalized to sum=1 (magnitude = predictive importance).
    abs_coefs = np.abs(coefs)
    total = float(abs_coefs.sum())
    if total <= 0:
        fitted = dict(DEFAULT_DIMENSION_WEIGHTS)
    else:
        fitted = {name: float(abs_coefs[i] / total) for i, name in enumerate(WEIGHTED_DIMENSIONS)}

    # Threshold tuning: split samples by engagement median, find score thresholds
    # that best separate high/low engagement. ponytail: simple quantile heuristic.
    med = float(np.median(y))
    w_vec = np.array([fitted[n] for n in WEIGHTED_DIMENSIONS])
    high = [float(X[i] @ w_vec) * 100 for i in range(n) if y[i] >= med]
    low = [float(X[i] @ w_vec) * 100 for i in range(n) if y[i] < med]
    pass_t, reject_t = _tune_thresholds(high, low)

    return TrainingReport(
        account_id=None,
        n_samples=n,
        fitted_weights=fitted,
        pass_threshold=pass_t,
        reject_threshold=reject_t,
        r_squared=r_squared,
        note="fitted from engagement weak labels",
    )


def _tune_thresholds(high: list[float], low: list[float]) -> tuple[float, float]:
    """Tune pass/reject thresholds from high/low engagement weighted scores.

    pass = high-group 25th percentile (most low-engagement content stays below).
    reject = low-group 75th percentile (clearly weak content falls below).
    Clamped to sensible bands; falls back to defaults if groups too small.
    """
    import numpy as np

    if len(high) < 3 or len(low) < 3:
        return DEFAULT_PASS_THRESHOLD, DEFAULT_REJECT_THRESHOLD
    pass_t = float(np.percentile(high, 25))
    reject_t = float(np.percentile(low, 75))
    # Keep ordering sane and within plausible bands.
    pass_t = max(60.0, min(85.0, pass_t))
    reject_t = max(40.0, min(60.0, reject_t))
    if pass_t <= reject_t:
        pass_t, reject_t = DEFAULT_PASS_THRESHOLD, DEFAULT_REJECT_THRESHOLD
    return pass_t, reject_t


async def fetch_labeled_samples(account_id: str | None, limit: int = 5000) -> list[dict[str, Any]]:
    """Fetch samples that have an engagement weak label (for training)."""
    from psycopg.rows import dict_row

    pool = get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        if account_id:
            await cur.execute(
                "SELECT * FROM evaluator_samples WHERE account_id = %s "
                "AND engagement IS NOT NULL ORDER BY created_at DESC LIMIT %s",
                (account_id, limit),
            )
        else:
            await cur.execute(
                "SELECT * FROM evaluator_samples WHERE engagement IS NOT NULL "
                "ORDER BY created_at DESC LIMIT %s",
                (limit,),
            )
        return list(await cur.fetchall())


async def train_weights(account_id: str | None = None, *, apply: bool = False) -> TrainingReport:
    """Train weights from labeled samples; optionally write back to evaluator_config.

    ponytail: non-blocking on DB failure — returns a report with defaults + note.
    """
    try:
        samples = await fetch_labeled_samples(account_id)
    except Exception as e:
        logger.warning(
            "train_weights: fetch failed, using defaults: %s: %s",
            type(e).__name__,
            e,
        )
        samples = []

    report = fit_weights(samples)
    report.account_id = account_id

    if not apply:
        report.note = report.note + " (dry-run, not applied)"
        return report

    if report.n_samples < MIN_TRAIN_SAMPLES:
        return report  # keep defaults, don't write

    # Write fitted weights + thresholds back to DB — single executemany on one
    # connection instead of 11 serial set_weight calls (11 pool acquisitions).
    try:
        items = [(f"weight.{name}", w) for name, w in report.fitted_weights.items()]
        items.append(("threshold.pass", report.pass_threshold))
        items.append(("threshold.reject", report.reject_threshold))
        await _set_weights_batch(items, account_id)
        report.applied = True
    except Exception as e:
        logger.warning("train_weights: apply failed: %s: %s", type(e).__name__, e)
        report.note = report.note + f" (apply failed: {e})"
    return report


# ── Prompt epoch co-evolution (Red Queen epoch boundary) ──

# bias_severity levels → prompt措辞注入。evolve 脚本根据近期样本 bias_check 表现在这些间切换。
# standard = epoch-1 默认；strict/very_strict = 面板偏宽松时加严；lenient = 面板过严时放宽。
BIAS_SEVERITY_LEVELS = ("lenient", "standard", "strict", "very_strict")

# Decision bands for mean bias_severity (0-100, 越高越糟).
# High mean → panel lenient (偏倚少被检出) → tighten. Low mean → panel harsh → relax.
LENIENT_BAND = 75.0
HARSH_BAND = 45.0


def next_severity(current: str, avg_bias: float | None) -> str:
    """Pick next epoch's bias_severity from current + recent bias_check mean.

    ponytail: rule-driven epoch evolution (not LLM self-rewrite). Steps one level
    at a time toward the signal; no-op if signal missing or in standard band.
    """
    if avg_bias is None:
        return current  # no samples → no evolution
    idx = BIAS_SEVERITY_LEVELS.index(current) if current in BIAS_SEVERITY_LEVELS else 1
    if avg_bias >= LENIENT_BAND and idx < len(BIAS_SEVERITY_LEVELS) - 1:
        return BIAS_SEVERITY_LEVELS[idx + 1]  # tighten
    if avg_bias <= HARSH_BAND and idx > 0:
        return BIAS_SEVERITY_LEVELS[idx - 1]  # relax
    return current  # within standard band, hold


BIAS_SEVERITY_NOTES: dict[str, str] = {
    "lenient": "（当前 epoch: 面板近期偏严，本 epoch 适度放宽对模糊表达的判定，保持与人类均衡）",
    "standard": "（当前 epoch: 标准严苛度，与人类评审同等）",
    "strict": "（当前 epoch: 面板近期偏宽松，本 epoch 加严对套路化/AI 味表达的判定）",
    "very_strict": (
        "（当前 epoch: 面板近期明显过度接受 AI 内容，本 epoch 对模糊/套路化表达从严，宁可误杀）"
    ),
}


@dataclass
class PromptEpoch:
    """One prompt epoch — pins evaluation criteria for self-improvement stability."""

    epoch_id: int
    bias_severity: str
    note: str
    active: bool
    created_at: str


async def get_active_epoch() -> PromptEpoch:
    """Return the active epoch; falls back to a synthetic default if DB unavailable."""
    from psycopg.rows import dict_row

    try:
        pool = get_pool()
        async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT * FROM evaluator_prompt_epochs WHERE active = TRUE "
                "ORDER BY epoch_id DESC LIMIT 1"
            )
            row = await cur.fetchone()
            if row:
                return PromptEpoch(
                    epoch_id=int(row["epoch_id"]),
                    bias_severity=str(row["bias_severity"]),
                    note=str(row.get("note") or ""),
                    active=True,
                    created_at=str(row.get("created_at") or ""),
                )
    except Exception as e:
        logger.debug("get_active_epoch failed, using default: %s", e)
    return PromptEpoch(0, "standard", "default (no DB)", True, "")


async def list_epochs() -> list[PromptEpoch]:
    """List all epochs, newest first."""
    from psycopg.rows import dict_row

    pool = get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute("SELECT * FROM evaluator_prompt_epochs ORDER BY epoch_id DESC")
        rows = await cur.fetchall()
    return [
        PromptEpoch(
            epoch_id=int(r["epoch_id"]),
            bias_severity=str(r["bias_severity"]),
            note=str(r.get("note") or ""),
            active=bool(r["active"]),
            created_at=str(r.get("created_at") or ""),
        )
        for r in rows
    ]


async def activate_epoch(epoch_id: int) -> bool:
    """Activate one epoch, deactivating all others. Returns True if epoch existed."""
    pool = get_pool()
    async with pool.connection() as conn:
        from psycopg.rows import dict_row

        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT epoch_id FROM evaluator_prompt_epochs WHERE epoch_id = %s", (epoch_id,)
            )
            if not await cur.fetchone():
                return False
        await conn.execute("UPDATE evaluator_prompt_epochs SET active = FALSE")
        await conn.execute(
            "UPDATE evaluator_prompt_epochs SET active = TRUE WHERE epoch_id = %s", (epoch_id,)
        )
    return True


async def create_epoch(bias_severity: str, note: str = "") -> PromptEpoch:
    """Create a new epoch and activate it (deactivating others).

    ponytail: new epoch auto-activates — epoch boundary = criteria switch per
    RQGM theory (within-epoch criteria stay fixed for self-improvement stability).
    """
    if bias_severity not in BIAS_SEVERITY_LEVELS:
        raise ValueError(f"bias_severity must be one of {BIAS_SEVERITY_LEVELS}")
    now = datetime.now(UTC).isoformat()
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute("UPDATE evaluator_prompt_epochs SET active = FALSE")
        from psycopg.rows import dict_row

        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "INSERT INTO evaluator_prompt_epochs (bias_severity, note, active, created_at) "
                "VALUES (%s, %s, TRUE, %s) RETURNING epoch_id",
                (bias_severity, note, now),
            )
            row = await cur.fetchone()
            eid = int(row["epoch_id"]) if row else -1
    return PromptEpoch(eid, bias_severity, note, True, now)


async def avg_bias_score(limit: int = 100) -> float | None:
    """Mean bias_severity across recent samples — the signal for epoch evolution.

    bias_severity = 检测到的偏倚严重度（越高越糟）。High mean → panel is lenient
    (seldom flags bias) → next epoch should tighten. Low mean → panel is harsh
    → next epoch should relax.

    旧样本无 bias_severity 字段时回退 100 - bias_check.score（score=校准建议分，
    越高越无需调整，故反推 severity）。新样本由 LLM 独立产出 bias_severity。
    """
    from psycopg.rows import dict_row

    pool = get_pool()
    async with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            "SELECT dimensions FROM evaluator_samples ORDER BY created_at DESC LIMIT %s",
            (limit,),
        )
        rows = await cur.fetchall()
    scores: list[float] = []
    for r in rows:
        dims = r.get("dimensions") or []
        if isinstance(dims, str):
            try:
                dims = json.loads(dims)
            except (ValueError, TypeError):
                dims = []
        for d in dims:
            if isinstance(d, dict) and d.get("dimension") == "bias_check":
                sev = _to_float_severity(d.get("bias_severity"), d.get("score"))
                scores.append(sev)
    if not scores:
        return None
    return sum(scores) / len(scores)


def _to_float_severity(sev: Any, score: Any) -> float:
    """Resolve bias_severity: explicit field wins, else fall back to 100 - score."""
    try:
        if sev is not None:
            return float(sev)
    except (TypeError, ValueError):
        pass
    try:
        return 100.0 - float(score)
    except (TypeError, ValueError):
        return 100.0  # 无法解析 → 视为最大偏倚


# ── Online co-evolution trigger (event-driven, RQGM epoch boundary) ──

# New labeled samples required since the last epoch before auto-evolving again.
# Mirrors MIN_TRAIN_SAMPLES magnitude — enough signal for a stable refit.
MIN_EVOLVE_SAMPLES = 10

# In-process re-entry guard: one evolution per account at a time. The trigger
# is fire-and-forget from analyst_node, so concurrent publishes for the same
# account could otherwise kick off overlapping refits. ponytail: module-level
# set, per-account locks if throughput ever demands real concurrency.
_EVOLVING: set[str | None] = set()


async def count_labeled_since(since_iso: str, account_id: str | None) -> int:
    """Count engagement-labeled samples created after `since_iso`.

    `since_iso` is the active epoch's created_at — i.e. samples that arrived
    after the last evolution. None-account counts global samples.
    """
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        if account_id:
            await cur.execute(
                "SELECT COUNT(*) FROM evaluator_samples "
                "WHERE account_id = %s AND engagement IS NOT NULL AND created_at > %s",
                (account_id, since_iso),
            )
        else:
            await cur.execute(
                "SELECT COUNT(*) FROM evaluator_samples "
                "WHERE engagement IS NOT NULL AND created_at > %s",
                (since_iso,),
            )
        row = await cur.fetchone()
    return int(row[0]) if row else 0


def _emit_evolution_event(report: dict[str, Any]) -> None:
    """Emit EVALUATOR_EPOCH_EVOLVED so frontend/omp can observe self-evolution.

    ponytail: emit failure is swallowed — observability must never block or
    corrupt the evolution that just succeeded. thread_id=None (account-scoped
    event, not tied to one workflow).
    """
    try:
        from backend.realtime import EventBusService, EventType

        EventBusService.get_instance().emit(
            EventType.EVALUATOR_EPOCH_EVOLVED,
            thread_id=None,
            payload={
                "account_id": report.get("account_id"),
                "action": report.get("action"),
                "epoch": report.get("epoch"),
                "weight_training": report.get("weight_training"),
                "bias_avg": report.get("bias_avg"),
                "new_labeled_samples": report.get("new_labeled_samples"),
            },
        )
    except Exception as e:
        logger.debug("evaluator evolution event emit failed (non-blocking): %s", e)


async def maybe_evolve(account_id: str | None) -> dict[str, Any]:
    """Event-driven co-evolution: refit weights + advance epoch if enough new
    labeled samples have accrued since the last epoch boundary.

    Called fire-and-forget after backfill_engagement (post-publish feedback).
    Idempotent + non-blocking: returns early if the re-entry guard is held, the
    DB is down, or too few new samples. All failures degrade to a no-op log.

    Returns a small report dict for observability (caller may log it).
    """
    report: dict[str, Any] = {"account_id": account_id, "action": "skip"}
    try:
        if account_id in _EVOLVING:
            report["reason"] = "already-evolving"
            logger.debug("maybe_evolve skipped (already evolving): %s", account_id)
            return report

        epoch = await get_active_epoch()
        since = epoch.created_at or ""
        n_new = await count_labeled_since(since, account_id)
        report["new_labeled_samples"] = n_new
        if n_new < MIN_EVOLVE_SAMPLES:
            report["reason"] = f"below threshold ({n_new}<{MIN_EVOLVE_SAMPLES})"
            logger.info("maybe_evolve skip: only %d new labeled samples", n_new)
            return report

        _EVOLVING.add(account_id)
        try:
            # 1) Refit weights from the (now richer) labeled sample pool.
            tr = await train_weights(account_id, apply=True)
            report["weight_training"] = {
                "applied": tr.applied,
                "n_samples": tr.n_samples,
                "r_squared": round(tr.r_squared, 4),
            }

            # 2) Advance prompt epoch if bias signal moved out of band.
            avg = await avg_bias_score()
            target = next_severity(epoch.bias_severity, avg)
            report["bias_avg"] = round(avg, 2) if avg is not None else None
            report["epoch"] = {"from": epoch.bias_severity, "to": target}
            if target != epoch.bias_severity:
                note = (
                    f"auto-evolve: avg bias_severity={avg:.1f} from {n_new} new samples; "
                    f"weights refit r²={tr.r_squared:.3f}"
                )
                new_epoch = await create_epoch(target, note=note)
                report["epoch"]["created"] = new_epoch.epoch_id
                logger.info(
                    "maybe_evolve advanced epoch %s→%s (#%d) for %s",
                    epoch.bias_severity,
                    target,
                    new_epoch.epoch_id,
                    account_id,
                )
            else:
                logger.info(
                    "maybe_evolve refit weights only (epoch held at %s) for %s",
                    epoch.bias_severity,
                    account_id,
                )
            report["action"] = "evolved"
            _emit_evolution_event(report)
        finally:
            _EVOLVING.discard(account_id)
    except Exception as e:
        # ponytail: evolution must never block the publish path — swallow + log.
        report["action"] = "error"
        report["reason"] = str(e)
        logger.warning("maybe_evolve failed (non-blocking): %s: %s", type(e).__name__, e)
        _EVOLVING.discard(account_id)
    return report
