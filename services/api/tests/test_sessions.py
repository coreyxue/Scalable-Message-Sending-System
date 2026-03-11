"""
Tests for session endpoints:
  POST /sessions/direct      — open or retrieve a 1-on-1 DM session
  GET  /sessions/:id/members — list members of any session
"""
from services.api.tests.conftest import ALICE_ID, BOB_ID


async def test_create_direct_session_returns_session_id(alice_client):
    r = await alice_client.post("/sessions/direct", json={"other_user_id": BOB_ID})

    assert r.status_code == 200
    body = r.json()
    assert "session_id" in body
    assert "created" in body  # True on first call, False if session already exists


async def test_direct_session_is_idempotent(alice_client):
    """Calling /sessions/direct twice for the same pair must return the same session."""
    r1 = await alice_client.post("/sessions/direct", json={"other_user_id": BOB_ID})
    r2 = await alice_client.post("/sessions/direct", json={"other_user_id": BOB_ID})

    assert r1.json()["session_id"] == r2.json()["session_id"]
    assert r2.json()["created"] is False  # second call is a no-op


async def test_direct_session_from_other_side_returns_same_session(alice_client, bob_client):
    """Bob opening a DM with Alice must resolve to the same session Alice created."""
    alice_r = await alice_client.post("/sessions/direct", json={"other_user_id": BOB_ID})
    bob_r   = await bob_client.post("/sessions/direct",   json={"other_user_id": ALICE_ID})

    assert alice_r.json()["session_id"] == bob_r.json()["session_id"]


async def test_direct_session_has_both_users_as_members(alice_client):
    r = await alice_client.post("/sessions/direct", json={"other_user_id": BOB_ID})
    session_id = r.json()["session_id"]

    members_r = await alice_client.get(f"/sessions/{session_id}/members")
    assert members_r.status_code == 200

    member_ids = [m["id"] for m in members_r.json()]
    assert ALICE_ID in member_ids
    assert BOB_ID in member_ids


async def test_list_members_of_unknown_session_returns_404(alice_client):
    r = await alice_client.get("/sessions/00000000-0000-0000-0000-000000000000/members")

    assert r.status_code == 404


async def test_create_direct_session_requires_auth(client):
    r = await client.post("/sessions/direct", json={"other_user_id": BOB_ID})
    assert r.status_code == 422  # missing Authorization header
