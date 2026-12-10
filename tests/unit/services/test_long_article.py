"""Long-article plan (#?): mode, sectioning and POI projection."""

from __future__ import annotations

import pytest

from backend.services import long_article
from backend.services.long_article import evaluate_long_article, long_article_enabled


def _state(body: str, poi: str = "") -> dict:
    brief = {"poi": poi} if poi else {}
    return {
        "copy_content": {"selected_title": "标题", "body_text": body},
        "brief_content": brief,
    }


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(long_article.LONG_ARTICLE_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(long_article.LONG_ARTICLE_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert long_article_enabled() is False
        report = evaluate_long_article(_state("x" * 900))
        assert report.checked is False
        assert report.plan is None

    def test_checked_when_on(self, switch_on: None) -> None:
        assert evaluate_long_article(_state("短正文")).checked is True


class TestPlan:
    def test_short_body_is_standard(self, switch_on: None) -> None:
        report = evaluate_long_article(_state("短正文"))

        assert report.plan is not None
        assert report.plan.mode == "standard"
        assert report.plan.render_pages == 1
        assert report.plan.sections == ("短正文",)

    def test_long_body_is_sectioned(self, switch_on: None) -> None:
        report = evaluate_long_article(_state("x" * 900, poi="大理古城"))

        assert report.plan is not None
        assert report.plan.mode == "long_article"
        assert report.plan.render_pages == 3
        assert len(report.plan.sections) == 3
        assert report.plan.poi == "大理古城"

    def test_empty_body_has_no_pages(self, switch_on: None) -> None:
        report = evaluate_long_article(_state(""))

        assert report.plan is not None
        assert report.plan.mode == "standard"
        assert report.plan.render_pages == 0
        assert report.plan.sections == ()

    def test_payload_shape(self, switch_on: None) -> None:
        payload = evaluate_long_article(_state("x" * 900)).as_dict()

        assert payload["checked"] is True
        assert payload["mode"] == "long_article"
        assert payload["render_pages"] == 3
        assert "sections" in payload
