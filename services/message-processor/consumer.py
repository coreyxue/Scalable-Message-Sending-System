import json
import logging

from aiokafka import AIOKafkaConsumer

from shared.config import settings
from handler_message import handle_message
from handler_status import handle_status

logger = logging.getLogger(__name__)


async def create_consumer() -> AIOKafkaConsumer:
    consumer = AIOKafkaConsumer(
        "messages.inbound", "messages.status",
        bootstrap_servers=settings.kafka_bootstrap,
        group_id="message-processor",
        value_deserializer=lambda v: json.loads(v),
        auto_offset_reset="earliest",
    )
    await consumer.start()
    return consumer


async def run_consumer(consumer: AIOKafkaConsumer, db_pool, redis, producer) -> None:
    async for msg in consumer:
        try:
            if msg.topic == "messages.inbound":
                await handle_message(msg.value, db_pool, redis, producer)
            elif msg.topic == "messages.status":
                await handle_status(msg.value, db_pool, redis)
        except Exception:
            logger.exception("Error processing message from topic %s", msg.topic)
