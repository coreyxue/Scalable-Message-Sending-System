from fastapi import WebSocket

from shared.redis_keys import inbox_channel


async def subscribe_loop(redis, user_id: str, ws: WebSocket) -> None:
    pubsub = redis.pubsub()
    await pubsub.subscribe(inbox_channel(user_id))
    async for msg in pubsub.listen():
        if msg["type"] == "message":
            data = msg["data"]
            if isinstance(data, bytes):
                data = data.decode()
            await ws.send_text(data)
