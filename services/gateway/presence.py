import asyncio

from shared.redis_keys import presence_key


async def register(redis, user_id: str) -> None:
    await redis.set(presence_key(user_id), 1, ex=60)


async def deregister(redis, user_id: str) -> None:
    await redis.delete(presence_key(user_id))


async def heartbeat_loop(redis, user_id: str) -> None:
    while True:
        await asyncio.sleep(30)
        await redis.set(presence_key(user_id), 1, ex=60)
