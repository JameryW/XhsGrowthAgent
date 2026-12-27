"""Process-shared EffectLedger store used by API routes and scheduler jobs (M10).

The channel studio routes historically built an ``EffectLedger`` from the
compiled graph's artifact store (or a module-local fallback).  Scheduled
publish jobs run outside a FastAPI request, so they must share the same
ledger storage; the runtime binds the graph store at lifespan startup and
falls back to the process-local store otherwise.
"""

from __future__ import annotations

from typing import Any

from langgraph.store.memory import InMemoryStore

from backend.state.effects import EffectLedger

__all__ = [
    "get_shared_effect_ledger",
    "get_shared_effect_store",
    "reset_shared_effect_store",
    "set_shared_effect_store",
]

_fallback_store: InMemoryStore = InMemoryStore()
_shared_store: Any | None = None


def set_shared_effect_store(store: Any | None) -> None:
    """Bind the durable artifact store used by the runtime (or None to reset)."""
    global _shared_store
    _shared_store = store


def reset_shared_effect_store() -> None:
    """Reset both the bound store and fallback store (test isolation only)."""
    global _fallback_store, _shared_store
    _shared_store = None
    _fallback_store = InMemoryStore()


def get_shared_effect_store() -> Any:
    return _shared_store if _shared_store is not None else _fallback_store


def get_shared_effect_ledger() -> EffectLedger:
    return EffectLedger(get_shared_effect_store())
