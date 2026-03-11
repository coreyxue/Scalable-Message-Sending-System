"""Integration tests for store.py against real MySQL."""
import uuid
import pytest

from shared.events import InboundMessage, StatusEvent
from store import (
    insert_message,
    upsert_status,
    get_session_members,
    get_message_sender,
)
from tests.conftest import ALICE_ID, BOB_ID, SESSION_ID


@pytest.mark.asyncio
async def test_insert_message(db_pool, seeded_session):
    msg_id = str(uuid.uuid4())
    event = InboundMessage(
        msg_id=msg_id,
        session_id=SESSION_ID,
        sender_id=ALICE_ID,
        body="hello",
        type="text",
    )
    await insert_message(db_pool, event)

    async with db_pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT body FROM messages WHERE session_id = %s AND id = %s",
                (SESSION_ID, msg_id),
            )
            row = await cur.fetchone()

    assert row is not None
    assert row[0] == "hello"


@pytest.mark.asyncio
async def test_insert_message_idempotent(db_pool, seeded_session):
    msg_id = str(uuid.uuid4())
    event = InboundMessage(
        msg_id=msg_id,
        session_id=SESSION_ID,
        sender_id=ALICE_ID,
        body="hello",
    )
    await insert_message(db_pool, event)
    await insert_message(db_pool, event)  # INSERT IGNORE — should not raise


@pytest.mark.asyncio
async def test_upsert_status(db_pool, seeded_session):
    msg_id = str(uuid.uuid4())
    event = InboundMessage(msg_id=msg_id, session_id=SESSION_ID, sender_id=ALICE_ID, body="hi")
    await insert_message(db_pool, event)

    status_event = StatusEvent(
        session_id=SESSION_ID,
        msg_id=msg_id,
        user_id=BOB_ID,
        status="delivered",
    )
    await upsert_status(db_pool, status_event)

    async with db_pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT status FROM message_statuses"
                " WHERE session_id=%s AND msg_id=%s AND user_id=%s",
                (SESSION_ID, msg_id, BOB_ID),
            )
            row = await cur.fetchone()
    assert row[0] == "delivered"

    status_event.status = "read"
    await upsert_status(db_pool, status_event)

    async with db_pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT status FROM message_statuses"
                " WHERE session_id=%s AND msg_id=%s AND user_id=%s",
                (SESSION_ID, msg_id, BOB_ID),
            )
            row = await cur.fetchone()
    assert row[0] == "read"


@pytest.mark.asyncio
async def test_get_session_members(db_pool, seeded_session):
    members = await get_session_members(db_pool, SESSION_ID)
    assert set(members) == {ALICE_ID, BOB_ID}


@pytest.mark.asyncio
async def test_get_message_sender(db_pool, seeded_session):
    msg_id = str(uuid.uuid4())
    event = InboundMessage(msg_id=msg_id, session_id=SESSION_ID, sender_id=ALICE_ID, body="yo")
    await insert_message(db_pool, event)

    sender = await get_message_sender(db_pool, SESSION_ID, msg_id)
    assert sender == ALICE_ID


@pytest.mark.asyncio
async def test_get_message_sender_not_found(db_pool, seeded_session):
    sender = await get_message_sender(db_pool, SESSION_ID, "nonexistent-msg-id")
    assert sender is None
