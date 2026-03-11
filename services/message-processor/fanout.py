import asyncio

from aiokafka import AIOKafkaProducer

from shared.events import InboundMessage, PushNotification
from shared.redis_keys import presence_key, inbox_channel
from producer import produce


async def fanout_to_recipients(
    redis,
    producer: AIOKafkaProducer,
    recipient_ids: list[str],
    payload: str,
    msg: InboundMessage,
) -> None:
    async def deliver_one(user_id: str) -> None:
        is_online = await redis.exists(presence_key(user_id))
        if is_online:
            await redis.publish(inbox_channel(user_id), payload)
        else:
            push = PushNotification(
                recipient_id=user_id,
                session_id=msg.session_id,
                msg_id=msg.msg_id,
                sender_id=msg.sender_id,
                preview=msg.body[:100],
            )
            await produce(producer, "notifications.push", user_id, push)

    await asyncio.gather(*[deliver_one(uid) for uid in recipient_ids])
