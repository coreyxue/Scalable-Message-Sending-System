"""
Tests for group endpoints:
  GET  /groups                 — list all groups
  POST /groups                 — create a group
  POST /groups/:id/join        — join a group
  GET  /groups/:id/members     — list members
"""
from services.api.tests.conftest import ALICE_ID, BOB_ID


async def test_create_group_returns_id_and_name(alice_client):
    r = await alice_client.post("/groups", json={"name": "alpha"})

    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "alpha"
    assert "id" in body


async def test_created_group_appears_in_list(alice_client):
    create_r = await alice_client.post("/groups", json={"name": "beta"})
    group_id = create_r.json()["id"]

    list_r = await alice_client.get("/groups")

    assert list_r.status_code == 200
    ids = [g["id"] for g in list_r.json()]
    assert group_id in ids


async def test_group_list_includes_member_count(alice_client):
    create_r = await alice_client.post("/groups", json={"name": "gamma"})
    group_id = create_r.json()["id"]

    list_r = await alice_client.get("/groups")

    group = next(g for g in list_r.json() if g["id"] == group_id)
    # Creator is auto-joined, so member_count must be at least 1
    assert group["member_count"] >= 1


async def test_creator_is_auto_joined(alice_client):
    r = await alice_client.post("/groups", json={"name": "delta"})
    group_id = r.json()["id"]

    members_r = await alice_client.get(f"/groups/{group_id}/members")

    assert members_r.status_code == 200
    member_ids = [m["id"] for m in members_r.json()]
    assert ALICE_ID in member_ids


async def test_another_user_can_join(alice_client, bob_client):
    create_r = await alice_client.post("/groups", json={"name": "epsilon"})
    group_id = create_r.json()["id"]

    join_r = await bob_client.post(f"/groups/{group_id}/join")
    assert join_r.status_code == 200

    members_r = await alice_client.get(f"/groups/{group_id}/members")
    member_ids = [m["id"] for m in members_r.json()]
    assert BOB_ID in member_ids


async def test_join_is_idempotent(alice_client):
    create_r = await alice_client.post("/groups", json={"name": "zeta"})
    group_id = create_r.json()["id"]

    # Alice is already a member; joining again must not error
    r1 = await alice_client.post(f"/groups/{group_id}/join")
    r2 = await alice_client.post(f"/groups/{group_id}/join")
    assert r1.status_code == 200
    assert r2.status_code == 200

    members_r = await alice_client.get(f"/groups/{group_id}/members")
    alice_entries = [m for m in members_r.json() if m["id"] == ALICE_ID]
    assert len(alice_entries) == 1  # exactly one row, not duplicated


async def test_join_nonexistent_group_returns_404(alice_client):
    r = await alice_client.post("/groups/00000000-0000-0000-0000-000000000000/join")

    assert r.status_code == 404


async def test_list_groups_requires_auth(client):
    # Missing Authorization header → FastAPI returns 422 (required header absent)
    r = await client.get("/groups")
    assert r.status_code == 422


async def test_list_groups_rejects_invalid_token(client):
    r = await client.get("/groups", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401
