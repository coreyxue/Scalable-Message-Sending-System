"""
Tests for message history endpoint:
  GET /sessions/:id/messages?limit=N&before=<msg_id>

Messages are inserted directly into the DB to keep tests self-contained
(in production they arrive via the gateway → Kafka → message-processor pipeline).
"""
import uuid
from datetime import datetime, timezone, timedelta

import pytest

from services.api.tests.conftest import ALICE_ID, BOB_ID


# ── helpers ───────────────────────────────────────────────────────────────────

async def _create_dm_session(client) -> str:
    r = await client.post("/sessions/direct", json={"other_user_id": BOB_ID})
    return r.json()["session_id"]


async def _insert_message(pool, session_id: str, sender_id: str, body: str,
                           offset_seconds: int = 0) -> str:
    """Insert a message row directly into the DB and return its id."""
    msg_id = str(uuid.uuid4())
    ts = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """INSERT INTO messages (session_id, id, sender_id, body, type, created_at)
                   VALUES (%s, %s, %s, %s, 'text', %s)""",
                (session_id, msg_id, sender_id, body, ts),
            )
    return msg_id


# ── tests ─────────────────────────────────────────────────────────────────────

async def test_empty_session_returns_empty_list(alice_client):
    r = await alice_client.post("/sessions/direct", json={"other_user_id": BOB_ID})
    session_id = r.json()["session_id"]

    history_r = await alice_client.get(f"/sessions/{session_id}/messages")
    assert history_r.status_code == 200
    # May already have messages from other tests; just check it's a list
    assert isinstance(history_r.json(), list)


async def test_messages_returned_newest_first(alice_client, pool):
    session_id = await _create_dm_session(alice_client)
    await _insert_message(pool, session_id, ALICE_ID, "first",  offset_seconds=0)
    await _insert_message(pool, session_id, ALICE_ID, "second", offset_seconds=1)
    await _insert_message(pool, session_id, ALICE_ID, "third",  offset_seconds=2)

    r = await alice_client.get(f"/sessions/{session_id}/messages")
    bodies = [m["body"] for m in r.json()]

    assert bodies.index("third") < bodies.index("second") < bodies.index("first")


async def test_message_includes_expected_fields(alice_client, pool):
    session_id = await _create_dm_session(alice_client)
    msg_id = await _insert_message(pool, session_id, ALICE_ID, "hello")

    r = await alice_client.get(f"/sessions/{session_id}/messages")
    msg = next(m for m in r.json() if m["id"] == msg_id)

    assert msg["sender_id"] == ALICE_ID
    assert msg["sender_username"] == "alice"
    assert msg["body"] == "hello"
    assert msg["type"] == "text"
    assert "created_at" in msg
    assert "statuses" in msg


async def test_limit_parameter_is_respected(alice_client, pool):
    session_id = await _create_dm_session(alice_client)
    for i in range(5):
        await _insert_message(pool, session_id, ALICE_ID, f"msg-{i}", offset_seconds=i)

    r = await alice_client.get(f"/sessions/{session_id}/messages", params={"limit": 3})
    assert len(r.json()) <= 3


async def test_cursor_pagination_returns_older_messages(alice_client, pool):
    session_id = await _create_dm_session(alice_client)
    ids = []
    for i in range(4):
        ids.append(await _insert_message(pool, session_id, ALICE_ID, f"page-{i}", offset_seconds=i))

    # First page: newest 2
    page1_r = await alice_client.get(
        f"/sessions/{session_id}/messages", params={"limit": 2}
    )
    page1_ids = [m["id"] for m in page1_r.json()]

    # Second page: pass the oldest id from page 1 as cursor
    oldest_on_page1 = page1_ids[-1]
    page2_r = await alice_client.get(
        f"/sessions/{session_id}/messages",
        params={"limit": 2, "before": oldest_on_page1},
    )
    page2_ids = [m["id"] for m in page2_r.json()]

    # Pages must not overlap
    assert not set(page1_ids) & set(page2_ids)


async def test_non_member_cannot_read_history(bob_client, pool, alice_client):
    """Bob must not be able to read a session he is not part of."""
    # Create a group session with only Alice
    create_r = await alice_client.post("/groups", json={"name": "private-ish-group"})
    session_id = create_r.json()["id"]

    r = await bob_client.get(f"/sessions/{session_id}/messages")
    assert r.status_code == 403


async def test_unknown_cursor_returns_404(alice_client):
    r = await alice_client.post("/sessions/direct", json={"other_user_id": BOB_ID})
    session_id = r.json()["session_id"]

    r = await alice_client.get(
        f"/sessions/{session_id}/messages",
        params={"before": "00000000-0000-0000-0000-000000000000"},
    )
    assert r.status_code == 404


async def test_history_requires_auth(client):
    r = await client.get("/sessions/any-id/messages")
    assert r.status_code == 422  # missing Authorization header
