"""Extra GEO-matrix collision dimensions (ledger #106, deterministic subset)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from backend.services import collision_guard
from backend.services.collision_guard import build_candidate, evaluate_matrix_collisions
from backend.services.geo_matrix import GEO_MATRIX_ENV, geo_matrix_enabled
from backend.services.visibility_contracts import (
    NoteFingerprint,
    detect_cross_account_collisions,
)


def _note(note_id: str, account: str, *, hashtags=("#川西", "#自驾")) -> NoteFingerprint:
    return NoteFingerprint(
        note_id=note_id,
        account_id=account,
        title="川西冬季自驾",
        body="甲乙丙丁" if account == "a1" else "戊己庚辛",
        published_at="2026-12-20T08:00:00+00:00"
        if account == "a1"
        else "2026-12-20T18:00:00+00:00",
        hashtags=hashtags,
    )


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(GEO_MATRIX_ENV, raising=False)

    assert geo_matrix_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(GEO_MATRIX_ENV, value)

    assert geo_matrix_enabled() is True


def test_extra_dimensions_are_off_by_default() -> None:
    findings = detect_cross_account_collisions(_note("n1", "a1"), [_note("n2", "a2")])

    assert findings == []


def test_title_and_hashtag_dimensions_are_reported_when_on() -> None:
    findings = detect_cross_account_collisions(
        _note("n1", "a1"),
        [_note("n2", "a2", hashtags=("川西", "自驾"))],
        extra_dimensions=True,
    )

    assert len(findings) == 1
    assert set(findings[0].reasons) >= {"title_similarity", "hashtag_overlap"}
    assert set(findings[0].actions) >= {"rewrite_title", "rotate_hashtags"}


def test_candidate_carries_hashtags() -> None:
    candidate = build_candidate(
        {
            "account_id": "a1",
            "copy_content": {
                "selected_title": "标题",
                "body_text": "正文",
                "hashtags": ["#川西", "自驾", ""],
            },
        }
    )

    assert candidate is not None
    assert candidate.hashtags == ("#川西", "自驾")


@pytest.mark.asyncio
async def test_evaluate_passes_the_extra_dimensions_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(collision_guard.COLLISION_ENV, "1")
    monkeypatch.setenv(GEO_MATRIX_ENV, "1")
    state = {
        "account_id": "a1",
        "copy_content": {
            "selected_title": "标题",
            "body_text": "正文",
            "hashtags": ["#川西"],
        },
    }
    with patch.object(
        collision_guard, "detect_cross_account_collisions", return_value=[]
    ) as detect:
        await evaluate_matrix_collisions(state, None, ledger=[])

    assert detect.call_args.kwargs["extra_dimensions"] is True
