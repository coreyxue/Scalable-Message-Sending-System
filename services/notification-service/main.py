"""
notification-service — stub push notification delivery.

Consumes the `notifications.push` Kafka topic and logs each payload.
Replace sender.send() with real APNs/FCM/Web Push calls to go live.
"""
import asyncio
import logging

from shared.config import settings
from consumer import create_consumer, run_consumer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main() -> None:
    logger.info("Starting notification-service")
    consumer = await create_consumer()
    try:
        await run_consumer(consumer)
    finally:
        logger.info("Shutting down notification-service")
        await consumer.stop()


if __name__ == "__main__":
    asyncio.run(main())
