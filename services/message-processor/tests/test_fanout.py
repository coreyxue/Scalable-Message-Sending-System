"""Integration tests for fanout.py against real Redis."""
import json
import pytest
from unittest.mock import AsyncMock, patch

from shared.events import InboundMessage
from shared.redis_keys import presence_key, inbox_channel
from fanout import fanout_to_recipients
from tests.conftest import ALICE_ID, BOB_ID, SESSION_ID


@pytest.mark.asyncio
async def test_fanout_online_user(redis_client):
    """Online user receives message via Redis pub/sub."""
    msg_id = "msg-fanout-online-001"
    await redis_client.set(presence_key(BOB_ID), "gateway-1", ex=60)

    producer = AsyncMock()
    event = InboundMessage(
        msg_id=msg_id,
        session_id=SESSION_ID,
        sender_id=ALICE_ID,
        body="hello bob",
    )
    payload = json.dumps({"type": "message", "body": "hello bob"})

    pubsub = redis_client.pubsub()
    await pubsub.subscribe(inbox_channel(BOB_ID))

    await fanout_to_recipients(redis_client, producer, [BOB_ID], payload, event)

    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
    assert msg is not None
    assert msg["data"] == payload

    await pubsub.unsubscribe(inbox_channel(BOB_ID))
    await pubsub.aclose()
    await redis_client.delete(presence_key(BOB_ID))


@pytest.mark.asyncio
async def test_fanout_offline_user(redis_client):
    """Offline user gets a push notification via Kafka."""
    msg_id = "msg-fanout-offline-002"
    await redis_client.delete(presence_key(BOB_ID))

    producer = AsyncMock()
    event = InboundMessage(
        msg_id=msg_id,
        session_id=SESSION_ID,
        sender_id=ALICE_ID,
        body="hello offline bob",
    )
    payload = json.dumps({"type": "message", "body": "hello offline bob"})

    with patch("fanout.produce", new_callable=AsyncMock) as mock_produce:
        await fanout_to_recipients(redis_client, producer, [BOB_ID], payload, event)
        mock_produce.assert_called_once()
        _, topic, key, push = mock_produce.call_args[0]
        assert topic == "notifications.push"
        assert key == BOB_ID
