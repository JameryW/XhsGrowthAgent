"""Surface typography fingerprint — deterministic de-AI-taste seam (ledger #109/#115).

SurfacePrint (arXiv:2611.35225) shows that post-trained LLMs converge on a
shared *typographic dialect*: Markdown bold residue, Unicode em dashes, rigid
blank-line rhythm, and a narrow set of decorative emoji.  RedNote's own corpus
(ECA, arXiv:2612.07075) shows human notes lean on platform-native bracket
emoji such as ``[笑哭R]`` instead.  This module implements the zero-API subset:
count the tells, score them, and (opt-in) scrub the safe ones.

Opt-in ``XHS_SURFACE_PRINT``: unset means the review payload keeps its exact
shape and ``polish_copy`` output is untouched.  The report is advisory except
for the scrubber, which only removes unambiguous typographic residue.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "SURFACE_PRINT_ENV",
    "SurfaceReport",
    "SurfaceScrub",
    "evaluate_surface_print",
    "inspect_surface",
    "scrub_surface",
    "surface_constraints",
    "surface_print_enabled",
]

SURFACE_PRINT_ENV = "XHS_SURFACE_PRINT"

_TRUTHY = frozenset({"1", "true", "yes", "on"})

_MD_BOLD_RE = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", re.DOTALL)
_MD_UNDERSCORE_BOLD_RE = re.compile(r"__(?=\S)(.+?)(?<=\S)__", re.DOTALL)
_MD_HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+\S", re.MULTILINE)
_MD_CODE_FENCE_RE = re.compile(r"^[ \t]{0,3}```", re.MULTILINE)
_MD_QUOTE_RE = re.compile(r"^[ \t]{0,3}>[ \t]?\S", re.MULTILINE)
_MD_BULLET_RE = re.compile(r"^[ \t]{0,3}[-*+][ \t]+\S", re.MULTILINE)
_MD_SEPARATOR_RE = re.compile(r"^[ \t]{0,3}(?:-{3,}|\*{3,}|_{3,})[ \t]*$", re.MULTILINE)
_MD_SEPARATOR_LINE_RE = re.compile(r"^[ \t]{0,3}(?:-{3,}|\*{3,}|_{3,})[ \t]*(?:\n|$)", re.MULTILINE)
_MD_HEADING_PREFIX_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+", re.MULTILINE)
_MD_QUOTE_PREFIX_RE = re.compile(r"^[ \t]{0,3}>[ \t]?", re.MULTILINE)
_MD_CODE_FENCE_LINE_RE = re.compile(r"^[ \t]{0,3}```[^\n]*(?:\n|$)", re.MULTILINE)

_GAP_RE = re.compile(r"\n(?:[ \t]*\n)+")
_EM_DASH_RE = re.compile(r"—+")
_DASH_BETWEEN_CJK_RE = re.compile(r"(?<=[\u4e00-\u9fff])\s*—+\s*(?=[\u4e00-\u9fff])")
_SINGLE_ELLIPSIS_RE = re.compile(r"(?<!…)…(?!…)")
_ASCII_ELLIPSIS_RE = re.compile(r"(?<![A-Za-z0-9_.])\.{3,}(?![A-Za-z0-9_.])")
_TRAILING_SPACE_RE = re.compile(r"[ \t]+$", re.MULTILINE)
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_DOUBLE_COMMA_RE = re.compile(r"，{2,}")
_LEADING_PUNCT_RE = re.compile(r"^[，,、\s]+")

_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
_AI_EMOJI_CHARS = frozenset(
    {
        "✨",
        "🔥",
        "💡",
        "📌",
        "🎯",
        "🚀",
        "✅",
        "❌",
        "⭐",
        "💯",
        "👇",
        "👉",
        "📝",
        "📊",
        "⚠",
        "❗",
        "❓",
    }
)
_PLATFORM_EMOJI_RE = re.compile(r"\[([\u4e00-\u9fffA-Za-z]{1,8})\]")
# Common Xiaohongshu native bracket emoji; the ``…R`` suffix form (e.g.
# ``[笑哭R]``) is recognised structurally, so this vocabulary only needs the
# suffix-less spellings.
_PLATFORM_EMOJI_VOCAB = frozenset(
    {
        "doge",
        "ok",
        "吃瓜",
        "打call",
        "星星眼",
        "暗中观察",
        "种草",
        "拔草",
        "捂脸",
        "裂开",
        "思考",
        "旺柴",
        "买爆",
        "机智",
        "赞",
        "爱心",
        "鼓掌",
        "派对",
        "烟花",
        "比心",
        "害羞",
        "飞吻",
        "咖啡",
        "干杯",
        "加油",
        "睡觉",
        "嘘",
        "哭",
        "绝望",
        "发呆",
        "亲亲",
        "色",
        "微笑",
        "灵光一闪",
        "困",
        "晕",
        "嘿哈",
        "酸了",
    }
)

_DECORATIVE_EMOJI_ISSUE_THRESHOLD = 3
_UNIFORM_MIN_PARAGRAPHS = 5
_UNIFORM_MAX_LENGTH_SPREAD = 10


@dataclass(frozen=True)
class SurfaceReport:
    """One deterministic surface-typography inspection."""

    checked: bool = False
    text_length: int = 0
    fingerprint: float = 0.0
    markdown: dict[str, int] = field(default_factory=dict)
    punctuation: dict[str, int] = field(default_factory=dict)
    whitespace: dict[str, Any] = field(default_factory=dict)
    emoji: dict[str, Any] = field(default_factory=dict)
    issues: tuple[dict[str, Any], ...] = ()

    def as_dict(self) -> dict[str, Any]:
        if not self.checked:
            return {"checked": False}
        return {
            "checked": True,
            "text_length": self.text_length,
            "fingerprint": round(self.fingerprint, 4),
            "markdown": self.markdown,
            "punctuation": self.punctuation,
            "whitespace": self.whitespace,
            "emoji": self.emoji,
            "issues": list(self.issues),
        }


@dataclass(frozen=True)
class SurfaceScrub:
    """Result of deterministic typographic cleanup."""

    text: str
    changes: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {"text": self.text, "changes": list(self.changes)}


def surface_print_enabled() -> bool:
    """Is the surface-typography seam switched on?"""
    return os.environ.get(SURFACE_PRINT_ENV, "").strip().lower() in _TRUTHY


def _platform_emoji_count(text: str) -> int:
    count = 0
    for match in _PLATFORM_EMOJI_RE.finditer(text):
        inner = match.group(1)
        if inner.endswith("R") or inner.lower() in _PLATFORM_EMOJI_VOCAB:
            count += 1
    return count


def _gap_lengths(text: str) -> list[int]:
    return [match.group(0).count("\n") - 1 for match in _GAP_RE.finditer(text)]


def _paragraphs(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"\n[ \t]*\n", text) if part.strip()]


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def inspect_surface(text: str) -> SurfaceReport:
    """Count the SurfacePrint / ECA tells in one note draft."""
    text = text or ""
    bold = len(_MD_BOLD_RE.findall(text)) + len(_MD_UNDERSCORE_BOLD_RE.findall(text))
    heading = len(_MD_HEADING_RE.findall(text))
    code_fence = len(_MD_CODE_FENCE_RE.findall(text))
    quote = len(_MD_QUOTE_RE.findall(text))
    bullet = len(_MD_BULLET_RE.findall(text))
    separator = len(_MD_SEPARATOR_RE.findall(text))
    em_dash_runs = len(_EM_DASH_RE.findall(text))
    en_dash = text.count("–")
    ellipsis = text.count("…")
    curly_quotes = sum(text.count(char) for char in "“”‘’")
    unicode_bullets = sum(text.count(char) for char in "•◦▪▫●○■□◆◇")
    arrows = sum(text.count(char) for char in "→←↑↓↔⇒")
    middot = text.count("·")
    nbsp = text.count("\u00a0") + text.count("\u3000")
    zero_width = sum(text.count(char) for char in "\u200b\u200c\u200d\ufeff")

    paragraphs = _paragraphs(text)
    lengths = [len(part) for part in paragraphs]
    gaps = _gap_lengths(text)
    uniform_paragraphs = (
        len(paragraphs) >= _UNIFORM_MIN_PARAGRAPHS
        and len(gaps) >= _UNIFORM_MIN_PARAGRAPHS - 1
        and len(set(gaps)) == 1
        and max(lengths) - min(lengths) <= _UNIFORM_MAX_LENGTH_SPREAD
    )

    unicode_emoji = len(_EMOJI_RE.findall(text))
    decorative_emoji = sum(text.count(char) for char in _AI_EMOJI_CHARS)
    platform_emoji = _platform_emoji_count(text)
    emoji_total = unicode_emoji + platform_emoji
    platform_ratio = platform_emoji / emoji_total if emoji_total else 0.0

    text_length = len(text)
    per_1k = 1000.0 / text_length if text_length else 0.0
    dash_per_1k = em_dash_runs * per_1k
    issues: list[dict[str, Any]] = []

    def add_issue(kind: str, message: str, severity: float, **evidence: Any) -> None:
        issues.append(
            {
                "kind": kind,
                "message": message,
                "severity": round(_clamp01(severity), 3),
                **evidence,
            }
        )

    if bold:
        add_issue(
            "markdown_residue",
            "正文残留 Markdown 加粗（**…**），小红书不渲染，属模型排版方言",
            1.0,
            count=bold,
        )
    if heading or code_fence or separator:
        add_issue(
            "markdown_residue",
            "残留 Markdown 标题 / 代码围栏 / 分隔线，人工笔记不会这样排版",
            0.9,
            heading=heading,
            code_fence=code_fence,
            separator=separator,
        )
    if quote or bullet:
        add_issue(
            "markdown_residue",
            "残留 Markdown 引用或列表标记，建议改成口语分行",
            0.45,
            quote=quote,
            bullet=bullet,
        )
    if em_dash_runs >= 2 and dash_per_1k >= 2.0:
        add_issue(
            "unicode_dash",
            "Unicode 长破折号密度偏高，模型爱用它连接分句",
            0.6,
            runs=em_dash_runs,
            per_1k=round(dash_per_1k, 2),
        )
    if decorative_emoji >= _DECORATIVE_EMOJI_ISSUE_THRESHOLD:
        add_issue(
            "decorative_emoji",
            "装饰性 Unicode 表情过多（✨🔥💡 一类），不像真人随手打的",
            0.55,
            decorative=decorative_emoji,
        )
    if platform_emoji == 0 and unicode_emoji >= 2:
        add_issue(
            "platform_emoji_gap",
            "没有小红书原生方括号表情（如 [笑哭R]），表情风格偏通用模型",
            0.35,
            unicode=unicode_emoji,
        )
    if uniform_paragraphs:
        add_issue(
            "uniform_rhythm",
            "空行间隔与段落长度过于整齐，缺少手写笔记的节奏差",
            0.5,
            paragraphs=len(paragraphs),
            gap=gaps[0] if gaps else 0,
        )
    if nbsp or zero_width:
        add_issue(
            "invisible_whitespace",
            "含不可见空白字符（NBSP / 全角空格 / 零宽字符）",
            0.4,
            nbsp=nbsp,
            zero_width=zero_width,
        )

    score = 0.0
    if bold:
        score += 0.35
    if heading or code_fence or separator:
        score += 0.2
    score += 0.2 * min(1.0, dash_per_1k / 4.0)
    score += 0.15 * min(1.0, decorative_emoji / 3.0)
    if uniform_paragraphs:
        score += 0.15
    if platform_emoji == 0 and unicode_emoji >= 2:
        score += 0.1

    issues.sort(key=lambda item: float(item["severity"]), reverse=True)
    return SurfaceReport(
        checked=True,
        text_length=text_length,
        fingerprint=_clamp01(score),
        markdown={
            "bold": bold,
            "heading": heading,
            "code_fence": code_fence,
            "quote": quote,
            "bullet": bullet,
            "separator": separator,
        },
        punctuation={
            "em_dash_runs": em_dash_runs,
            "en_dash": en_dash,
            "ellipsis": ellipsis,
            "curly_quote": curly_quotes,
            "bullet": unicode_bullets,
            "arrow": arrows,
            "middot": middot,
        },
        whitespace={
            "paragraph_count": len(paragraphs),
            "gap_lengths": gaps,
            "uniform_paragraphs": uniform_paragraphs,
            "nbsp": nbsp,
            "zero_width": zero_width,
        },
        emoji={
            "unicode_total": unicode_emoji,
            "decorative": decorative_emoji,
            "platform_native": platform_emoji,
            "platform_ratio": round(platform_ratio, 4),
        },
        issues=tuple(issues),
    )


def evaluate_surface_print(state: Mapping[str, Any] | None) -> SurfaceReport:
    """Build the review payload's surface report from the current copy."""
    if not surface_print_enabled():
        return SurfaceReport(checked=False)
    data = state if isinstance(state, Mapping) else {}
    copy = data.get("copy_content")
    copy = copy if isinstance(copy, Mapping) else {}
    title = str(copy.get("selected_title") or copy.get("title") or "")
    body = str(copy.get("body_text") or copy.get("body") or "")
    cta = str(copy.get("cta") or "")
    return inspect_surface("\n".join(part for part in (title, body, cta) if part.strip()))


def scrub_surface(text: str) -> SurfaceScrub:
    """Strip unambiguous model typography; never touches wording.

    The scrubber is intentionally conservative: it removes Markdown residue,
    invisible spaces, rigid blank-line runs, and CJK-clause em dashes.  It does
    not rewrite sentence structure, which stays a POLISH-model decision.
    """
    source = text or ""
    if not source.strip():
        return SurfaceScrub(text=source)
    out = source
    changes: list[str] = []

    cleaned = out
    for char in "\u200b\u200c\u200d\ufeff":
        cleaned = cleaned.replace(char, "")
    cleaned = cleaned.replace("\u00a0", " ").replace("\u3000", " ")
    if cleaned != out:
        changes.append("surface: removed invisible whitespace")
        out = cleaned

    cleaned = _MD_BOLD_RE.sub(r"\1", out)
    cleaned = _MD_UNDERSCORE_BOLD_RE.sub(r"\1", cleaned)
    if cleaned != out:
        changes.append("surface: stripped markdown bold")
        out = cleaned

    cleaned = _MD_HEADING_PREFIX_RE.sub("", out)
    cleaned = _MD_QUOTE_PREFIX_RE.sub("", cleaned)
    cleaned = _MD_SEPARATOR_LINE_RE.sub("", cleaned)
    cleaned = _MD_CODE_FENCE_LINE_RE.sub("", cleaned)
    if cleaned != out:
        changes.append("surface: stripped markdown structure")
        out = cleaned

    cleaned = _DASH_BETWEEN_CJK_RE.sub("，", out)
    if cleaned != out:
        changes.append("surface: normalized unicode dash")
        out = cleaned

    cleaned = _SINGLE_ELLIPSIS_RE.sub("……", out)
    cleaned = _ASCII_ELLIPSIS_RE.sub("……", cleaned)
    if cleaned != out:
        changes.append("surface: normalized ellipsis")
        out = cleaned

    cleaned = _TRAILING_SPACE_RE.sub("", out)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned)
    if cleaned != out:
        changes.append("surface: trimmed whitespace runs")
        out = cleaned

    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", out)
    if cleaned != out:
        changes.append("surface: collapsed blank-line runs")
        out = cleaned

    cleaned = _DOUBLE_COMMA_RE.sub("，", out)
    cleaned = _LEADING_PUNCT_RE.sub("", cleaned)
    if cleaned != out:
        changes.append("surface: cleaned punctuation after removal")
        out = cleaned

    return SurfaceScrub(text=out.strip(), changes=tuple(changes))


def surface_constraints(report: SurfaceReport, *, limit: int = 4) -> str:
    """Render surface issues as a compact POLISH constraint block."""
    if not report.checked:
        return ""
    if not report.issues:
        return "排版体检通过：保持自然分行与口语标点，勿使用 Markdown 加粗或长破折号。"
    lines = ["排版指纹约束（逐条落实）："]
    for issue in report.issues[:limit]:
        lines.append(f"- {issue['message']}")
    lines.append("- 用平台原生方括号表情（如 [笑哭R]）代替装饰性符号；破折号改逗号或句号。")
    return "\n".join(lines)
