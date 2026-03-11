"""
Kafka consumer for the notifications.push topic.
"""
import json
import logging

from aiokafka import AIOKafkaConsumer

from shared.config import settings
import sender

logger = logging.getLogger(__name__)


async def create_consumer() -> AIOKafkaConsumer:
    consumer = AIOKafkaConsumer(
        "notifications.push",
        bootstrap_servers=settings.kafka_bootstrap,
        group_id="notification-service",
        value_deserializer=lambda v: json.loads(v),
        auto_offset_reset="earliest",
    )
    await consumer.start()
    return consumer


async def run_consumer(consumer: AIOKafkaConsumer) -> None:
    async for msg in consumer:
        try:
            await sender.send(msg.value)
        except Exception:
            logger.exception("Error processing push notification")
