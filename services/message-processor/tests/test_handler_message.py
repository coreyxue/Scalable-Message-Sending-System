"""Unit tests for handler_message.py — store and fanout are mocked."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from handler_message import handle_message
from tests.conftest import ALICE_ID, BOB_ID, SESSION_ID


@pytest.mark.asyncio
async def test_handle_message_stores_and_fans_out():
    data = {
        "msg_id": "test-msg-001",
        "session_id": SESSION_ID,
        "sender_id": ALICE_ID,
        "body": "hello",
        "type": "text",
    }

    with (
        patch("handler_message.store.insert_message", new_callable=AsyncMock) as mock_insert,
        patch(
            "handler_message.store.get_session_members",
            new_callable=AsyncMock,
            return_value=[ALICE_ID, BOB_ID],
        ) as mock_members,
        patch(
            "handler_message.fanout.fanout_to_recipients", new_callable=AsyncMock
        ) as mock_fanout,
    ):
        await handle_message(data, MagicMock(), MagicMock(), MagicMock())

        mock_insert.assert_called_once()
        mock_members.assert_called_once_with(mock_insert.call_args[0][0], SESSION_ID)

        recipients = mock_fanout.call_args[0][2]
        assert ALICE_ID not in recipients
        assert BOB_ID in recipients


@pytest.mark.asyncio
async def test_handle_message_excludes_sender():
    """Sender is never in the fanout recipient list."""
    data = {
        "msg_id": "test-msg-002",
        "session_id": SESSION_ID,
        "sender_id": ALICE_ID,
        "body": "solo message",
        "type": "text",
    }

    with (
        patch("handler_message.store.insert_message", new_callable=AsyncMock),
        patch(
            "handler_message.store.get_session_members",
            new_callable=AsyncMock,
            return_value=[ALICE_ID],
        ),
        patch(
            "handler_message.fanout.fanout_to_recipients", new_callable=AsyncMock
        ) as mock_fanout,
    ):
        await handle_message(data, MagicMock(), MagicMock(), MagicMock())

        recipients = mock_fanout.call_args[0][2]
        assert recipients == []
