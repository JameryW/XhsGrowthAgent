"""Minimal single-process broker for the legacy MCP HTTP+SSE transport (M6-2)."""

from __future__ import annotations

import asyncio
import contextlib
import secrets
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

__all__ = ["McpSseBroker", "McpSseSession", "get_default_sse_broker"]


@dataclass
class McpSseSession:
    session_id: str
    owner_user_id: str
    queue: asyncio.Queue[dict[str, Any]] = field(default_factory=lambda: asyncio.Queue(maxsize=100))


class McpSseBroker:
    """Owner-scoped, bounded in-memory SSE session broker."""

    def __init__(self, *, max_sessions: int = 100) -> None:
        self._max_sessions = max(1, int(max_sessions))
        self._sessions: OrderedDict[str, McpSseSession] = OrderedDict()

    def create(self, owner_user_id: str) -> McpSseSession:
        owner = (owner_user_id or "").strip()
        if not owner:
            raise ValueError("owner_user_id is required for an MCP SSE session")
        session_id = f"mcp_{secrets.token_urlsafe(18)}"
        session = McpSseSession(session_id=session_id, owner_user_id=owner)
        self._sessions[session_id] = session
        while len(self._sessions) > self._max_sessions:
            self._sessions.popitem(last=False)
        return session

    def get(self, session_id: str, *, owner_user_id: str) -> McpSseSession | None:
        session = self._sessions.get(session_id or "")
        if session is None or session.owner_user_id != (owner_user_id or "").strip():
            return None
        return session

    def publish(
        self,
        session_id: str,
        *,
        owner_user_id: str,
        message: dict[str, Any],
    ) -> bool:
        session = self.get(session_id, owner_user_id=owner_user_id)
        if session is None:
            return False
        try:
            session.queue.put_nowait(message)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                session.queue.get_nowait()
            session.queue.put_nowait(message)
        return True

    def close(self, session_id: str, *, owner_user_id: str) -> None:
        if self.get(session_id, owner_user_id=owner_user_id) is not None:
            self._sessions.pop(session_id, None)

    def count(self) -> int:
        return len(self._sessions)

    def reset(self) -> None:
        self._sessions.clear()


_default_broker = McpSseBroker()


def get_default_sse_broker() -> McpSseBroker:
    return _default_broker
