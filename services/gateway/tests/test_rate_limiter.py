"""
Integration tests for the token-bucket rate limiter against real Redis.
The Lua script must run on a real Redis instance to be meaningful.
"""
import pytest

from shared.config import settings
from shared.redis_keys import rate_limit_key
from services.gateway.rate_limiter import consume_token


@pytest.mark.asyncio
async def test_first_token_allowed(redis_client):
    uid = "rl-test-allow"
    await redis_client.delete(rate_limit_key(uid))

    allowed = await consume_token(redis_client, uid)
    assert allowed is True
    await redis_client.delete(rate_limit_key(uid))


@pytest.mark.asyncio
async def test_exhausted_bucket_rejected(redis_client):
    uid = "rl-test-exhaust"
    await redis_client.delete(rate_limit_key(uid))

    # Drain all tokens (capacity = 20 by default)
    for _ in range(settings.rate_limit_capacity):
        await consume_token(redis_client, uid)

    rejected = await consume_token(redis_client, uid)
    assert rejected is False
    await redis_client.delete(rate_limit_key(uid))


@pytest.mark.asyncio
async def test_bucket_allows_up_to_capacity(redis_client):
    uid = "rl-test-capacity"
    await redis_client.delete(rate_limit_key(uid))

    results = [await consume_token(redis_client, uid) for _ in range(settings.rate_limit_capacity)]
    assert all(results), "All tokens within capacity should be allowed"
    await redis_client.delete(rate_limit_key(uid))


@pytest.mark.asyncio
async def test_independent_users_have_separate_buckets(redis_client):
    uid_a, uid_b = "rl-user-a", "rl-user-b"
    await redis_client.delete(rate_limit_key(uid_a))
    await redis_client.delete(rate_limit_key(uid_b))

    # Exhaust uid_a
    for _ in range(settings.rate_limit_capacity):
        await consume_token(redis_client, uid_a)

    # uid_b should still be allowed
    assert await consume_token(redis_client, uid_b) is True

    await redis_client.delete(rate_limit_key(uid_a))
    await redis_client.delete(rate_limit_key(uid_b))
