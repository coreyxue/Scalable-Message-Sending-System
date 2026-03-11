import asyncio
import logging

import redis.asyncio

from shared.config import settings
from shared.db import create_pool
from producer import create_producer
from consumer import create_consumer, run_consumer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main() -> None:
    logger.info("Starting message-processor")

    db_pool = await create_pool()
    redis_client = redis.asyncio.from_url(settings.redis_url)
    producer = await create_producer()
    consumer = await create_consumer()

    try:
        await run_consumer(consumer, db_pool, redis_client, producer)
    finally:
        logger.info("Shutting down message-processor")
        await consumer.stop()
        await producer.stop()
        await redis_client.aclose()
        db_pool.close()
        await db_pool.wait_closed()


if __name__ == "__main__":
    asyncio.run(main())
