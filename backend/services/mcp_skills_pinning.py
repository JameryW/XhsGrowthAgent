"""Placeholder contract for external MCP skills/playbooks pinning (ledger #113).

The repository has no external MCP skills client yet.  This module is the
reviewable pinning surface a future client must call before injecting a skill
into a prompt: SHA-256 of the skill text must equal the digest pinned by the
operator.  Unpinned or changed skills are refused; there is no implicit trust.

It is intentionally not wired to any runtime: with no external client there is
nothing to pin.  The API is stable so a loader can call it without weakening
the rule "only pinned skills reach L0-L2".
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass

__all__ = [
    "SkillPinDecision",
    "content_sha256",
    "parse_skill_pins",
    "pin_line",
    "verify_skill",
]

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class SkillPinDecision:
    name: str
    digest: str
    allowed: bool
    reason: str

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "digest": self.digest,
            "allowed": self.allowed,
            "reason": self.reason,
        }


def content_sha256(content: str | bytes) -> str:
    """SHA-256 of a skill/playbook body (UTF-8 text or bytes)."""
    data = content if isinstance(content, bytes) else str(content).encode()
    return hashlib.sha256(data).hexdigest()


def parse_skill_pins(text: str) -> dict[str, str]:
    """Parse ``name=sha256`` lines; ignore blanks/comments; reject malformed pins."""
    pins: dict[str, str] = {}
    for line_no, raw in enumerate(str(text or "").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"line {line_no}: expected name=sha256")
        name, digest = (part.strip() for part in line.split("=", 1))
        digest = digest.lower()
        if not name:
            raise ValueError(f"line {line_no}: empty skill name")
        if not _HEX64.match(digest):
            raise ValueError(f"line {line_no}: digest must be 64 hex characters")
        if name in pins and pins[name] != digest:
            raise ValueError(f"line {line_no}: conflicting pins for {name!r}")
        pins[name] = digest
    return pins


def pin_line(name: str, content: str | bytes) -> str:
    """Produce the operator-facing pin line for one skill/playbook."""
    return f"{name}={content_sha256(content)}"


def verify_skill(
    name: str,
    content: str | bytes,
    pins: Mapping[str, str],
) -> SkillPinDecision:
    """Allow only a listed skill whose current digest matches its pin."""
    digest = content_sha256(content)
    expected = pins.get(name)
    if expected is None:
        return SkillPinDecision(name=name, digest=digest, allowed=False, reason="not_pinned")
    if expected.lower() != digest:
        return SkillPinDecision(
            name=name,
            digest=digest,
            allowed=False,
            reason="digest_mismatch",
        )
    return SkillPinDecision(name=name, digest=digest, allowed=True, reason="ok")
