"""Comment-thread affect context (ledger #89, deterministic subset)."""

from __future__ import annotations

import pytest

from backend.services.affective_threads import (
    AFFTOM_ENV,
    affective_thread_enabled,
    build_thread_contexts,
    detect_affect_cues,
)


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(AFFTOM_ENV, raising=False)

    assert affective_thread_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(AFFTOM_ENV, value)

    assert affective_thread_enabled() is True


def test_detect_affect_cues() -> None:
    cues = detect_affect_cues("请问多少钱？有点贵还踩坑了，谢谢")

    assert set(cues) >= {"question", "price", "complaint", "gratitude"}


def test_thread_contexts_follow_reply_links() -> None:
    rows = [
        {"comment_id": "c1", "user_name": "u1", "content": "请问多少钱？", "reply_to": ""},
        {"comment_id": "c2", "user_name": "u2", "content": "有点贵，踩坑了", "reply_to": "c1"},
        {"comment_id": "c3", "user_name": "u3", "content": "谢谢，学到了", "reply_to": "c2"},
        {"comment_id": "c4", "user_name": "u4", "content": "感谢分享", "reply_to": ""},
        {"comment_id": "c5", "user_name": "u5", "content": "怎么退款", "reply_to": "missing"},
    ]

    contexts = build_thread_contexts(rows)

    for comment_id in ("c1", "c2", "c3"):
        assert contexts[comment_id]["root_comment_id"] == "c1"
        assert contexts[comment_id]["root_author"] == "u1"
        assert contexts[comment_id]["participants"] == ["u1", "u2", "u3"]
    assert contexts["c2"]["reply_to"] == "c1"
    assert set(contexts["c3"]["affect_cues"]) >= {
        "question",
        "price",
        "complaint",
        "gratitude",
    }
    assert contexts["c4"]["root_comment_id"] == "c4"
    assert contexts["c4"]["participants"] == ["u4"]
    assert contexts["c5"]["root_comment_id"] == "c5"
    assert contexts["c5"]["reply_to"] == "missing"


def test_cycle_terminates() -> None:
    rows = [
        {"comment_id": "c1", "user_name": "u1", "content": "a", "reply_to": "c2"},
        {"comment_id": "c2", "user_name": "u2", "content": "b", "reply_to": "c1"},
    ]

    contexts = build_thread_contexts(rows)

    assert contexts["c1"]["root_comment_id"] in {"c1", "c2"}
    assert contexts["c1"]["root_comment_id"] == contexts["c2"]["root_comment_id"]
