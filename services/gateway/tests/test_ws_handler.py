"""
Tests for the WebSocket handler routing logic.
All async gateway calls (presence, rate limiter, producer) are mocked —
their correctness is covered by dedicated test modules.
Uses Starlette's synchronous WebSocketTestSession.
"""
import json
from unittest.mock import AsyncMock, patch, MagicMock

import pytest
from starlette.testclient import TestClient

from shared.jwt import sign_token
from services.gateway.main import app

ALICE_ID = "aaaaaaaa-0000-0000-0000-000000000001"

# Patch targets (where the names are looked up in ws_handler)
_PATCHES = {
    "services.gateway.ws_handler.register": AsyncMock(),
    "services.gateway.ws_handler.deregister": AsyncMock(),
    "services.gateway.ws_handler.heartbeat_loop": AsyncMock(),
    "services.gateway.ws_handler.subscribe_loop": AsyncMock(),
    "services.gateway.ws_handler.produce": AsyncMock(),
}


def _make_client(consume_token_return=True):
    """Return a TestClient with all external deps mocked."""
    mock_redis = MagicMock()
    mock_producer = MagicMock()
    app.state.redis = mock_redis
    app.state.producer = mock_producer

    patches = {k: patch(k, new=AsyncMock()) for k in _PATCHES}
    patches["services.gateway.ws_handler.consume_token"] = patch(
        "services.gateway.ws_handler.consume_token",
        new=AsyncMock(return_value=consume_token_return),
    )
    for p in patches.values():
        p.start()

    client = TestClient(app, raise_server_exceptions=False)
    return client, patches


def _stop_patches(patches):
    for p in patches.values():
        p.stop()


# ── Auth ──────────────────────────────────────────────────────────────────────

def test_invalid_token_closes_4001():
    client, patches = _make_client()
    try:
        with client.websocket_connect("/ws?token=garbage") as ws:
            data = ws.receive()
            assert data["type"] == "websocket.close"
            assert data.get("code") == 4001
    finally:
        _stop_patches(patches)


def test_missing_token_closes_4001():
    client, patches = _make_client()
    try:
        with client.websocket_connect("/ws") as ws:
            data = ws.receive()
            assert data["type"] == "websocket.close"
            assert data.get("code") == 4001
    finally:
        _stop_patches(patches)


# ── Message frames ────────────────────────────────────────────────────────────

def test_message_frame_returns_ack():
    client, patches = _make_client(consume_token_return=True)
    token = sign_token(ALICE_ID)
    try:
        with client.websocket_connect(f"/ws?token={token}") as ws:
            ws.send_json({"type": "message", "session_id": "sess-1", "body": "hello"})
            resp = ws.receive_json()
            assert resp["type"] == "ack"
            assert "msg_id" in resp
    finally:
        _stop_patches(patches)


def test_rate_limited_returns_error_frame():
    client, patches = _make_client(consume_token_return=False)
    token = sign_token(ALICE_ID)
    try:
        with client.websocket_connect(f"/ws?token={token}") as ws:
            ws.send_json({"type": "message", "session_id": "sess-1", "body": "x"})
            resp = ws.receive_json()
            assert resp["type"] == "error"
            assert resp["code"] == "rate_limited"
    finally:
        _stop_patches(patches)


def test_delivered_frame_no_response():
    """delivered frames produce a Kafka event but send no WS response."""
    client, patches = _make_client()
    token = sign_token(ALICE_ID)
    try:
        with client.websocket_connect(f"/ws?token={token}") as ws:
            ws.send_json({"type": "delivered", "session_id": "sess-1", "msg_id": "m1"})
            # Send a follow-up message to confirm connection is still alive
            ws.send_json({"type": "message", "session_id": "sess-1", "body": "ping"})
            resp = ws.receive_json()
            assert resp["type"] == "ack"
    finally:
        _stop_patches(patches)


def test_read_frame_no_response():
    """read frames produce a Kafka event but send no WS response."""
    client, patches = _make_client()
    token = sign_token(ALICE_ID)
    try:
        with client.websocket_connect(f"/ws?token={token}") as ws:
            ws.send_json({"type": "read", "session_id": "sess-1", "up_to_msg_id": "m5"})
            ws.send_json({"type": "message", "session_id": "sess-1", "body": "ping"})
            resp = ws.receive_json()
            assert resp["type"] == "ack"
    finally:
        _stop_patches(patches)
