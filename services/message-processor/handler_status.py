import json
import logging

from shared.events import StatusEvent
from shared.redis_keys import presence_key, inbox_channel
import store

logger = logging.getLogger(__name__)


async def handle_status(data: dict, db_pool, redis) -> None:
    event = StatusEvent(**data)

    await store.upsert_status(db_pool, event)

    sender_id = await store.get_message_sender(db_pool, event.session_id, event.msg_id)
    if sender_id is None:
        logger.warning(
            "No message found for session=%s msg=%s", event.session_id, event.msg_id
        )
        return

    is_online = await redis.exists(presence_key(sender_id))
    if is_online:
        payload = json.dumps({
            "type": "status",
            "session_id": event.session_id,
            "msg_id": event.msg_id,
            "user_id": event.user_id,
            "status": event.status,
        })
        await redis.publish(inbox_channel(sender_id), payload)
