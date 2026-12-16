"""Read-only memory fact-chain API (ledger #100 / #107).

The fact chain already records which version supersedes which, and (since #107)
where a fact was distilled from.  This module exposes the current leaf facts and
the compilation's activation/masking state so an operator can inspect them
without loading a workflow checkpoint.  Nothing here writes to the chain.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from backend.api.account_scope import require_owned_account
from backend.api.deps import get_current_user
from backend.api.responses import ApiResponse, success
from backend.services.memory_chain import (
    current_facts,
    load_fact_records,
    reasoning_state_for_records,
)

router = APIRouter()


@router.get("/facts/{account_id}")
async def get_memory_facts(
    account_id: str,
    request: Request,
    include_history: bool = False,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Return the account's current facts, reasoning state and optional history."""
    await require_owned_account(str(user["id"]), account_id)
    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None)
    records = await load_fact_records(store, account_id)
    facts = current_facts(records)
    reasoning = reasoning_state_for_records(records)
    data: dict[str, Any] = {
        "account_id": account_id,
        "facts": facts,
        "reasoning": reasoning.as_dict(),
        "fact_count": len(facts),
    }
    if include_history:
        data["history"] = [record.as_dict() for record in records]
    return success(data=data)
