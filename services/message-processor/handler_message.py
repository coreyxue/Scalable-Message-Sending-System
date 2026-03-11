import asyncio
import json
import logging

from shared.events import InboundMessage
import store
import fanout

logger = logging.getLogger(__name__)


async def handle_message(data: dict, db_pool, redis, producer) -> None:
    event = InboundMessage(**data)

    created_at, sender_username = await asyncio.gather(
        store.insert_message(db_pool, event),
        store.get_username(db_pool, event.sender_id),
    )

    members = await store.get_session_members(db_pool, event.session_id)

    payload = json.dumps({
        "type": "message",
        "id": event.msg_id,
        "session_id": event.session_id,
        "sender_id": event.sender_id,
        "sender_username": sender_username or event.sender_id,
        "body": event.body,
        "msg_type": event.type,
        "created_at": created_at,
        "statuses": [],
    })

    await fanout.fanout_to_recipients(redis, producer, members, payload, event)
