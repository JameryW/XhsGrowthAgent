"""Bounded local Markdown scanner for the knowledge-vault read path (M9)."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any

__all__ = ["MAX_FILES", "scan_local_markdown"]

MAX_FILES = 200
MAX_FILE_BYTES = 256 * 1024
_HEADING_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_FRONTMATTER_TAGS_RE = re.compile(r"^tags:\s*\[(.*?)\]\s*$", re.MULTILINE)


def _title_for(text: str, fallback: str) -> str:
    match = _HEADING_RE.search(text)
    if match:
        title = match.group(1).strip()
        if title:
            return title[:300]
    return fallback[:300]


def _tags_for(text: str) -> list[str]:
    if not text.startswith("---"):
        return []
    end = text.find("\n---", 3)
    if end < 0:
        return []
    frontmatter = text[3:end]
    match = _FRONTMATTER_TAGS_RE.search(frontmatter)
    if not match:
        return []
    tags: list[str] = []
    for raw in match.group(1).split(","):
        tag = raw.strip().strip("'\"")
        if tag and tag not in tags:
            tags.append(tag[:64])
    return tags[:20]


def scan_local_markdown(
    directory: str,
    *,
    max_files: int = 50,
    max_file_bytes: int = MAX_FILE_BYTES,
) -> list[dict[str, Any]]:
    """Return deterministic Markdown signals from an explicit local directory.

    Hidden directories/files and symlinks are skipped.  At most
    ``max_files`` files are visited and each file is read up to
    ``max_file_bytes`` bytes.  Missing/non-directory paths raise ``ValueError``.
    """
    root = Path(directory).expanduser()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"knowledge source directory does not exist: {directory}")
    root = root.resolve()
    bounded_files = max(1, min(MAX_FILES, int(max_files)))
    bounded_bytes = max(256, min(MAX_FILE_BYTES, int(max_file_bytes)))

    candidates: list[Path] = []
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if not name.startswith(".") and not os.path.islink(os.path.join(current, name))
        )
        for name in sorted(filenames):
            if name.startswith(".") or not name.lower().endswith((".md", ".markdown")):
                continue
            path = Path(current) / name
            if path.is_symlink() or not path.is_file():
                continue
            candidates.append(path)
            if len(candidates) >= bounded_files:
                break
        if len(candidates) >= bounded_files:
            break

    signals: list[dict[str, Any]] = []
    for path in candidates:
        try:
            with path.open("rb") as handle:
                raw = handle.read(bounded_bytes + 1)
        except OSError:
            continue
        truncated = len(raw) > bounded_bytes
        text = raw[:bounded_bytes].decode("utf-8", errors="replace").strip()
        if not text:
            continue
        relative = path.relative_to(root).as_posix()
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        signals.append(
            {
                "title": _title_for(text, path.stem),
                "content": text,
                "source_ref": relative,
                "content_hash": digest,
                "tags": _tags_for(text),
                "truncated": truncated,
            }
        )
    return signals
