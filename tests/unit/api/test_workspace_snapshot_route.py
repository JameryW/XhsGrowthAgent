"""GET /api/workflow/workspace/{thread_id} — read-only workspace snapshot (#83)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from backend.api.errors import ValidationError, WorkflowNotFoundError
from backend.api.routes import _wf_application

_OWNED = "backend.api.routes._wf_application.assert_thread_owned"
_USER = {"id": "u1", "username": "ops"}


class _Graph:
    store = None

    def __init__(self, values):
        self._values = values

    async def aget_state(self, _config):
        return SimpleNamespace(values=self._values)


def _request(graph):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(graph=graph)))


async def _call(values, thread_id="thread-ws"):
    with patch(_OWNED, AsyncMock(return_value=None)):
        return await _wf_application.get_workspace_snapshot(
            thread_id, _request(_Graph(values)), _USER
        )


@pytest.mark.asyncio
async def test_returns_a_bounded_snapshot() -> None:
    values = {
        "draft_id": "draft-9",
        "evaluation_result": {"revision_hints": ["补价格依据"]},
        "messages": [{"role": "user", "content": "帮我写探店笔记"}],
    }

    response = await _call(values)

    data = response.data
    assert data["thread_id"] == "thread-ws"
    assert "active_draft_id: draft-9" in data["state"]
    assert "补价格依据" in data["state"]
    assert data["messages"][0]["role"] == "user"
    assert data["counts"]["candidates"] == 1
    assert data["generated_at"]


@pytest.mark.asyncio
async def test_missing_checkpoint_is_a_404() -> None:
    with pytest.raises(WorkflowNotFoundError):
        await _call({})


@pytest.mark.asyncio
async def test_blank_thread_id_is_rejected() -> None:
    with pytest.raises(ValidationError):
        await _call({}, thread_id="   ")


@pytest.mark.asyncio
async def test_ownership_is_checked_before_state_read() -> None:
    with (
        patch(_OWNED, AsyncMock(side_effect=WorkflowNotFoundError("x"))) as owned,
        pytest.raises(WorkflowNotFoundError),
    ):
        await _wf_application.get_workspace_snapshot(
            "thread-x", _request(_Graph({"draft_id": "d"})), _USER
        )

    owned.assert_awaited_once()
