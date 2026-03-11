import asyncio
import json
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from jose import JWTError

from shared.events import InboundMessage, StatusEvent
from shared.jwt import verify_token
from services.gateway.presence import deregister, heartbeat_loop, register
from services.gateway.producer import produce
from services.gateway.rate_limiter import consume_token
from services.gateway.subscription import subscribe_loop

ws_router = APIRouter()


@ws_router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, token: str = ""):
    await ws.accept()

    # Auth
    try:
        user_id = verify_token(token)
    except JWTError:
        await ws.close(code=4001)
        return

    redis = ws.app.state.redis
    producer = ws.app.state.producer

    await register(redis, user_id)

    heartbeat_task = asyncio.create_task(heartbeat_loop(redis, user_id))
    sub_task = asyncio.create_task(subscribe_loop(redis, user_id, ws))

    try:
        while True:
            data = await ws.receive_text()
            frame = json.loads(data)
            frame_type = frame.get("type")

            if frame_type == "message":
                if not await consume_token(redis, user_id):
                    await ws.send_text('{"type":"error","code":"rate_limited"}')
                    continue
                msg_id = str(uuid4())
                event = InboundMessage(
                    msg_id=msg_id,
                    session_id=frame["session_id"],
                    sender_id=user_id,
                    body=frame["body"],
                    type=frame.get("msg_type", "text"),
                )
                await produce(producer, "messages.inbound", frame["session_id"], event)
                await ws.send_text(json.dumps({
                    "type": "ack",
                    "msg_id": msg_id,
                    "session_id": frame["session_id"],
                    "body": frame["body"],
                    "msg_type": frame.get("msg_type", "text"),
                }))

            elif frame_type == "delivered":
                event = StatusEvent(
                    session_id=frame["session_id"],
                    msg_id=frame["msg_id"],
                    user_id=user_id,
                    status="delivered",
                )
                await produce(producer, "messages.status", frame["session_id"], event)

            elif frame_type == "read":
                event = StatusEvent(
                    session_id=frame["session_id"],
                    msg_id=frame["up_to_msg_id"],
                    user_id=user_id,
                    status="read",
                )
                await produce(producer, "messages.status", frame["session_id"], event)

    except WebSocketDisconnect:
        pass
    finally:
        heartbeat_task.cancel()
        sub_task.cancel()
        await deregister(redis, user_id)
