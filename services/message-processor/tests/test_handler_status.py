"""Unit tests for handler_status.py — store and Redis are mocked."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from handler_status import handle_status
from shared.redis_keys import inbox_channel
from tests.conftest import ALICE_ID, BOB_ID, SESSION_ID


@pytest.mark.asyncio
async def test_handle_status_notifies_online_sender():
    """Status receipt is published to the original sender when they are online."""
    data = {
        "session_id": SESSION_ID,
        "msg_id": "test-msg-status-001",
        "user_id": BOB_ID,
        "status": "delivered",
    }
    redis = AsyncMock()
    redis.exists = AsyncMock(return_value=1)

    with (
        patch("handler_status.store.upsert_status", new_callable=AsyncMock),
        patch(
            "handler_status.store.get_message_sender",
            new_callable=AsyncMock,
            return_value=ALICE_ID,
        ),
    ):
        await handle_status(data, MagicMock(), redis)

        redis.publish.assert_called_once()
        channel = redis.publish.call_args[0][0]
        assert channel == inbox_channel(ALICE_ID)


@pytest.mark.asyncio
async def test_handle_status_does_not_notify_offline_sender():
    """No pub/sub publish when the original sender is offline."""
    data = {
        "session_id": SESSION_ID,
        "msg_id": "test-msg-status-002",
        "user_id": BOB_ID,
        "status": "read",
    }
    redis = AsyncMock()
    redis.exists = AsyncMock(return_value=0)

    with (
        patch("handler_status.store.upsert_status", new_callable=AsyncMock),
        patch(
            "handler_status.store.get_message_sender",
            new_callable=AsyncMock,
            return_value=ALICE_ID,
        ),
    ):
        await handle_status(data, MagicMock(), redis)
        redis.publish.assert_not_called()


@pytest.mark.asyncio
async def test_handle_status_message_not_found():
    """No publish and no error when the message is not found in the DB."""
    data = {
        "session_id": SESSION_ID,
        "msg_id": "nonexistent-msg",
        "user_id": BOB_ID,
        "status": "delivered",
    }
    redis = AsyncMock()

    with (
        patch("handler_status.store.upsert_status", new_callable=AsyncMock),
        patch(
            "handler_status.store.get_message_sender",
            new_callable=AsyncMock,
            return_value=None,
        ),
    ):
        await handle_status(data, MagicMock(), redis)
        redis.publish.assert_not_called()
