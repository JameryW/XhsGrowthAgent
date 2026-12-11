"""Unit tests for the opt-in surface-typography fingerprint (ledger #109/#115)."""

from __future__ import annotations

from backend.services.surface_print import (
    evaluate_surface_print,
    inspect_surface,
    scrub_surface,
    surface_constraints,
)


def _issue_kinds(report) -> set[str]:
    return {str(issue["kind"]) for issue in report.issues}


def test_inspect_flags_markdown_residue_and_unicode_dashes() -> None:
    text = "## 川西自驾\n\n**重点**：折多山——11 月已经下雪——务必带防滑链。"
    report = inspect_surface(text)

    assert report.checked is True
    assert report.markdown["bold"] == 1
    assert report.markdown["heading"] == 1
    assert report.punctuation["em_dash_runs"] == 2
    assert report.fingerprint > 0
    assert "markdown_residue" in _issue_kinds(report)
    assert "unicode_dash" in _issue_kinds(report)


def test_scrub_strips_markdown_and_normalizes_dash_and_ellipsis() -> None:
    result = scrub_surface("## 标题\n\n**重点**——这是关键…")

    assert "**" not in result.text
    assert "##" not in result.text
    assert "——" not in result.text
    assert "重点，这是关键……" in result.text
    assert result.changes
    assert "surface: stripped markdown structure" in result.changes
    assert "surface: normalized unicode dash" in result.changes

    second = scrub_surface(result.text)
    assert second.text == result.text
    assert second.changes == ()


def test_platform_native_emoji_scores_lower_than_decorative_emoji() -> None:
    human = "这次真的踩坑了[笑哭R] 排队两小时才进去，建议早上七点到。"
    ai = "✨这次真的踩坑了✨ 排队两小时才进去，建议早上七点到。🔥💡"

    human_report = inspect_surface(human)
    ai_report = inspect_surface(ai)

    assert human_report.emoji["platform_native"] == 1
    assert human_report.emoji["platform_ratio"] == 1.0
    assert human_report.emoji["decorative"] == 0
    assert ai_report.emoji["platform_native"] == 0
    assert ai_report.emoji["decorative"] >= 3
    assert ai_report.fingerprint > human_report.fingerprint
    assert "decorative_emoji" in _issue_kinds(ai_report)


def test_uniform_paragraph_rhythm_is_flagged() -> None:
    paragraphs = [f"{index}号段落" + "内容" * 12 for index in range(1, 7)]
    report = inspect_surface("\n\n".join(paragraphs))

    assert report.whitespace["paragraph_count"] == 6
    assert report.whitespace["uniform_paragraphs"] is True
    assert "uniform_rhythm" in _issue_kinds(report)


def test_clean_human_copy_has_no_issues() -> None:
    text = (
        "周六去了趟折多山，雪厚到小腿。\n\n"
        "早上七点出发，路上几乎没车。\n\n"
        "[笑哭R] 下山的时候还是堵了半小时。"
    )
    report = inspect_surface(text)

    assert report.checked is True
    assert report.issues == ()
    assert report.fingerprint == 0.0


def test_evaluate_is_unchecked_when_switch_is_off(monkeypatch) -> None:
    monkeypatch.delenv("XHS_SURFACE_PRINT", raising=False)
    report = evaluate_surface_print({"copy_content": {"body_text": "**重点**"}})

    assert report.checked is False
    assert report.as_dict() == {"checked": False}


def test_evaluate_reads_title_body_and_cta_when_enabled(monkeypatch) -> None:
    monkeypatch.setenv("XHS_SURFACE_PRINT", "1")
    report = evaluate_surface_print(
        {
            "copy_content": {
                "selected_title": "**标题**",
                "body_text": "正文内容",
                "cta": "评论区聊聊",
            }
        }
    )

    assert report.checked is True
    assert report.markdown["bold"] == 1
    assert report.text_length == len("**标题**\n正文内容\n评论区聊聊")


def test_constraints_render_issue_messages() -> None:
    report = inspect_surface("**重点**——关键")

    text = surface_constraints(report)

    assert "排版指纹约束" in text
    assert "Markdown 加粗" in text
    assert surface_constraints(report, limit=1).count("- ") == 2


def test_scrub_keeps_clean_text_untouched() -> None:
    source = "早上七点出发，路上几乎没车。\n\n下午三点下山。"

    result = scrub_surface(source)

    assert result.text == source
    assert result.changes == ()
