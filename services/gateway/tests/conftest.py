"""
Shared fixtures for gateway tests.

Infrastructure fixtures connect to the already-running Docker containers
(Redis on localhost:6379, Kafka on localhost:9093).
"""
import pytest
import redis.asyncio as aioredis

ALICE_ID = "aaaaaaaa-0000-0000-0000-000000000001"
BOB_ID   = "aaaaaaaa-0000-0000-0000-000000000002"

REDIS_URL = "redis://localhost:6379"


@pytest.fixture
async def redis_client():
    """Real Redis client pointing at the Docker container."""
    r = aioredis.from_url(REDIS_URL, decode_responses=False)
    yield r
    await r.aclose()
