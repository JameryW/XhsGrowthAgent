"""Unit tests for the quick capture CLI command (M1-3)."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from backend.cli.main import app
from backend.db import captures as captures_db
from backend.db import personal_identity as pi


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    captures_db._reset_memory_store()
    pi._reset_memory_store()


def test_cli_capture_creates_and_distills_item() -> None:
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "capture",
            "核心框架：输入决定输出质量。但是只收藏不蒸馏没有复利。",
            "--source",
            "url",
            "--tags",
            "growth,ai",
            "--owner",
            "cli-user",
            "--distill",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "Capture Saved" in result.output
    assert "trust=external_document" in result.output
    assert "capprop_" in result.output
