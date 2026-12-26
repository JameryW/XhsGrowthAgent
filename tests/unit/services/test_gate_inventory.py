"""Safety-gate inventory: one public status row per opt-in switch."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from backend.services import gate_inventory
from backend.services.gate_inventory import (
    GATE_SPECS,
    collect_gate_statuses,
    enabled_gate_count,
)

_ROOT = Path(__file__).resolve().parents[3]

#: Constants that end in ``_ENV`` but are not safety gates: an API auth token and
#: the sub-switch/config paths of an already-inventoried gate.
#:
#: The scan below reads declared ``*_ENV`` constants only, on purpose.  Inline
#: ``os.getenv("XHS_...")`` calls are out of scope: most of them are paths, limits
#: and timeouts (~30 names) that must not fail this test, and a permission switch
#: read inline is invisible to an operator anyway — the fix is to declare it as a
#: constant (as ``XHS_ALLOW_OUTBOUND_DM`` now is), not to widen the whitelist.
_NON_GATE_ENVS = frozenset(
    {
        "XHS_SERVICE_TOKEN",
        "XHS_LOCAL_GUARD_TOKEN_REQUIRED",
        "XHS_LOCAL_BOOT_TOKEN_PATH",
        "XHS_LOCAL_ALLOWED_ORIGINS",
        # Retrieval/calibration strategy, not guards: they change how data is
        # read or labelled, not what is allowed to happen.
        "XHS_MEMORY_SCAN",
        "XHS_AUDIENCE_CALIBRATION",
        "XHS_AMORTIZED_QUESTIONS",
        "XHS_REMIND",
        "XHS_EVO_MEMORY",
        "XHS_PULSE_MEMORY",
        "XHS_TOOL_DESCRIPTION_GUARD",
        "XHS_CONFLICT_CLAIMS",
        "XHS_MOSAIC_BUDGET",
        "XHS_GEO_MATRIX",
        "XHS_FORK_ISOLATION",
        "XHS_AFFTOM",
        "XHS_EPIC_MEMORY",
        "XHS_RULE_REANCHOR",
        "XHS_SCOPE_MEMORY",
        "XHS_LOCAL_CLIP",
        "XHS_INTENT_FLOW",
    }
)

#: Mirrors ``CATEGORY_ORDER`` in ``frontend/src/components/settings/SafetyGatesPanel.vue``.
#: The panel filters by this list, so a gate filed under any other category is
#: registered but invisible — the same defect as an unregistered gate.
_PANEL_CATEGORIES = frozenset(
    {"publish", "content", "dm", "memory", "runtime", "quality", "security", "governance"}
)


def _env_constants() -> dict[str, str]:
    """Module-level ``*_ENV`` constants whose value is an ``XHS_*`` switch."""
    found: dict[str, str] = {}
    for path in sorted((_ROOT / "backend").rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in tree.body:
            target: ast.expr | None = None
            value: ast.expr | None = None
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target, value = node.targets[0], node.value
            elif isinstance(node, ast.AnnAssign):
                target, value = node.target, node.value
            if not isinstance(target, ast.Name) or not target.id.endswith("_ENV"):
                continue
            if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
                continue
            if value.value.startswith("XHS_"):
                found[value.value] = f"{path.relative_to(_ROOT)}:{node.lineno}"
    return found


class TestRegistry:
    def test_keys_and_envs_are_unique(self) -> None:
        keys = [spec.key for spec in GATE_SPECS]
        envs = [spec.env for spec in GATE_SPECS]

        assert len(keys) == len(set(keys))
        assert len(envs) == len(set(envs))

    def test_every_row_has_owner_and_effect(self) -> None:
        for spec in GATE_SPECS:
            assert spec.key
            assert spec.env
            assert spec.category
            assert spec.description

    def test_categories_match_the_settings_panel(self) -> None:
        """A gate outside the panel's category order is registered but unseen."""
        misplaced = {
            spec.key: spec.category for spec in GATE_SPECS if spec.category not in _PANEL_CATEGORIES
        }

        assert not misplaced, f"gate categories not rendered by SafetyGatesPanel: {misplaced}"

    def test_status_exposes_no_values(self) -> None:
        status = collect_gate_statuses()[0]

        assert set(status) == {"key", "env", "category", "description", "enabled"}


class TestStatus:
    def test_defaults_to_off(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for spec in GATE_SPECS:
            monkeypatch.delenv(spec.env, raising=False)

        statuses = collect_gate_statuses()

        assert all(row["enabled"] is False for row in statuses)
        assert enabled_gate_count(statuses) == 0

    @pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
    def test_truthy_values_enable(self, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
        monkeypatch.setenv("XHS_JEV_GATE", value)

        status = next(row for row in collect_gate_statuses() if row["key"] == "jev_gate")

        assert status["enabled"] is True

    @pytest.mark.parametrize("value", ["", "0", "false", "off", "  "])
    def test_other_values_stay_off(self, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
        monkeypatch.setenv("XHS_JEV_GATE", value)

        status = next(row for row in collect_gate_statuses() if row["key"] == "jev_gate")

        assert status["enabled"] is False

    def test_enabled_count(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for spec in GATE_SPECS:
            monkeypatch.delenv(spec.env, raising=False)
        monkeypatch.setenv("XHS_JEV_GATE", "1")
        monkeypatch.setenv("XHS_CLAIM_AUDIT", "true")

        statuses = collect_gate_statuses()

        assert enabled_gate_count() == 2
        assert enabled_gate_count(statuses) == 2

    def test_registry_covers_the_wired_publish_gates(self) -> None:
        envs = {spec.env for spec in gate_inventory.GATE_SPECS}

        assert {
            "XHS_INTERLOCK_PREFLIGHT",
            "XHS_JEV_GATE",
            "XHS_CLAIM_AUDIT",
            "XHS_MATRIX_COLLISION",
            "XHS_STRESS_GOVERNOR",
            "XHS_EVERGREEN_REVIVAL",
            "XHS_REPLY_GUARD",
            "XHS_MEMORY_CHAIN",
        } <= envs

    def test_every_gate_env_constant_is_inventoried(self) -> None:
        """A switch declared in code but absent here is invisible on the API."""
        documented = {spec.env for spec in GATE_SPECS}
        missing = {
            env: where
            for env, where in _env_constants().items()
            if env not in documented and env not in _NON_GATE_ENVS
        }

        assert not missing, f"gate env constants missing from GATE_SPECS: {missing}"

    def test_recently_wired_gates_are_visible(self) -> None:
        envs = {spec.env for spec in GATE_SPECS}

        assert {
            "XHS_COMPLETION_AUDIT",
            "XHS_LONG_ARTICLE",
            "XHS_BOOST_ADVISOR",
            "XHS_CARD_REWIND",
            "XHS_SURFACE_PRINT",
            "XHS_GAP_HINTS",
            "XHS_DM_TWO_HOP",
            "XHS_ABSTENTION_GATE",
            "XHS_TOOL_RECOVERY",
            "XHS_EVIDENCE_DESCRIPTOR",
            "XHS_AUTO_APPROVE_REHEARSAL",
            "XHS_OBLIGATION_LEDGER",
            "XHS_ALLOW_OUTBOUND_DM",
        } <= envs

    def test_abstention_gate_is_filed_under_quality(self) -> None:
        """It reroutes the evaluator's approved-but-low-score band, not DMs."""
        spec = next(spec for spec in GATE_SPECS if spec.key == "abstention_gate")

        assert spec.category == "quality"
