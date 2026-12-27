"""Unit tests for PersonalIdentity and ChannelBinding persistence (M0-1)."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from backend.db import personal_identity as pi


@dataclass
class _FakeXhsAccount:
    id: str
    name: str
    owner_user_id: str
    niche: str = ""


@pytest.fixture(autouse=True)
def _clean_memory_store() -> None:
    pi._reset_memory_store()


async def test_ensure_personal_identity_is_idempotent() -> None:
    first = await pi.ensure_personal_identity_for_owner("user-1", display_name="Alice")
    second = await pi.ensure_personal_identity_for_owner("user-1", display_name="Other Name")
    assert first.person_id == second.person_id
    assert first.display_name == "Alice"
    assert first.owner_user_id == "user-1"


async def test_multi_channel_binding_and_uniqueness() -> None:
    identity = await pi.ensure_personal_identity_for_owner("user-1", display_name="Alice")
    b1 = await pi.bind_channel(
        identity.person_id,
        "user-1",
        platform="xhs",
        account_ref="acc-1",
        display_name="XHS Main",
        scopes=("channel:read", "channel:write"),
    )
    b1_dup = await pi.bind_channel(
        identity.person_id,
        "user-1",
        platform="xhs",
        account_ref="acc-1",
        display_name="XHS Duplicate",
    )
    b2 = await pi.bind_channel(
        identity.person_id,
        "user-1",
        platform="own_site",
        account_ref="blog-main",
        display_name="Personal Blog",
        scopes=("channel:write",),
    )
    assert b1.channel_id == b1_dup.channel_id
    assert b1.channel_id != b2.channel_id

    all_bindings = await pi.list_channel_bindings(identity.person_id, owner_user_id="user-1")
    assert len(all_bindings) == 2
    xhs_only = await pi.list_channel_bindings(
        identity.person_id, owner_user_id="user-1", platform="xhs"
    )
    assert [b.channel_id for b in xhs_only] == [b1.channel_id]


async def test_cross_owner_isolation() -> None:
    alice = await pi.ensure_personal_identity_for_owner("alice", display_name="Alice")
    ch = await pi.bind_channel(
        alice.person_id,
        "alice",
        platform="own_site",
        account_ref="alice-site",
        display_name="Alice Site",
    )

    with pytest.raises(PermissionError):
        await pi.bind_channel(
            alice.person_id,
            "bob",
            platform="x",
            account_ref="hijack",
            display_name="Hijack",
        )

    assert await pi.get_channel_binding(ch.channel_id, owner_user_id="bob") is None
    assert (
        await pi.update_channel_binding(ch.channel_id, owner_user_id="bob", display_name="Hacked")
        is None
    )
    assert await pi.unbind_channel(ch.channel_id, owner_user_id="bob") is False
    assert await pi.get_channel_binding(ch.channel_id, owner_user_id="alice") is not None


async def test_sync_xhs_account_bindings_maps_legacy_accounts_idempotently() -> None:
    accounts = [
        _FakeXhsAccount(id="acc_a", name="A", owner_user_id="owner-1", niche="AI"),
        _FakeXhsAccount(id="acc_b", name="B", owner_user_id="owner-2", niche="Food"),
    ]
    first = await pi.sync_xhs_account_bindings("owner-1", accounts)
    second = await pi.sync_xhs_account_bindings("owner-1", accounts)
    assert len(first) == 1
    assert first[0].platform == "xhs"
    assert first[0].account_ref == "acc_a"
    assert first[0].config["legacy_account_id"] == "acc_a"
    assert first[0].channel_id == second[0].channel_id
