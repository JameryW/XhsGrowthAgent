"""Central wiring for Personal Growth Engine tables and FastAPI routes.

Keeping route mounts and table ensures here avoids shifting line-numbered
anchors inside ``backend/api/app.py`` pinned by ``docs/execution-plane.md``.
"""

from __future__ import annotations

from fastapi import FastAPI

__all__ = ["ensure_personal_growth_tables", "register_personal_growth_routes"]


async def ensure_personal_growth_tables() -> None:
    """Idempotently ensure all Personal Growth Engine DB tables exist."""
    from backend.db.canonical_assets import ensure_tables as ensure_canonical_assets
    from backend.db.captures import ensure_tables as ensure_captures
    from backend.db.channel_metrics import ensure_tables as ensure_channel_metrics
    from backend.db.growth_scorecard import ensure_tables as ensure_growth_scorecard
    from backend.db.personal_identity import ensure_tables as ensure_personal_identity
    from backend.scheduler.store import ensure_tables as ensure_scheduler

    await ensure_personal_identity()
    await ensure_captures()
    await ensure_canonical_assets()
    await ensure_scheduler()
    await ensure_growth_scorecard()
    await ensure_channel_metrics()


def register_personal_growth_routes(app: FastAPI) -> None:
    """Mount Personal Growth Engine routers onto the FastAPI application."""
    from backend.api.routes import captures, channels, growth, mcp, personal, scheduler

    app.include_router(personal.router, prefix="/api/personal", tags=["personal"])
    app.include_router(captures.router, prefix="/api/captures", tags=["captures"])
    app.include_router(channels.router, prefix="/api/channels", tags=["channels"])
    app.include_router(scheduler.router, prefix="/api/scheduler", tags=["scheduler"])
    app.include_router(mcp.router, prefix="/api/mcp", tags=["mcp"])
    app.include_router(growth.router, prefix="/api/growth", tags=["growth"])
