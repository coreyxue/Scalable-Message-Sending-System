"""
Integration tests for presence.py against real Redis.
"""
import asyncio
import pytest

from shared.redis_keys import presence_key
from services.gateway.presence import register, deregister, heartbeat_loop


@pytest.mark.asyncio
async def test_register_sets_key_with_ttl(redis_client):
    uid = "presence-test-user"
    await register(redis_client, uid)

    val = await redis_client.get(presence_key(uid))
    ttl = await redis_client.ttl(presence_key(uid))

    assert val is not None
    assert 0 < ttl <= 60
    await redis_client.delete(presence_key(uid))


@pytest.mark.asyncio
async def test_deregister_removes_key(redis_client):
    uid = "presence-test-deregister"
    await register(redis_client, uid)
    await deregister(redis_client, uid)

    val = await redis_client.get(presence_key(uid))
    assert val is None


@pytest.mark.asyncio
async def test_heartbeat_loop_refreshes_ttl(redis_client, monkeypatch):
    """Patch asyncio.sleep to avoid waiting 30s; verify the key is reset."""
    uid = "presence-test-heartbeat"
    await register(redis_client, uid)

    # Manually expire the key to simulate TTL drain
    await redis_client.expire(presence_key(uid), 1)

    sleep_calls = []
    call_count = 0

    async def fast_sleep(n):
        nonlocal call_count
        sleep_calls.append(n)
        call_count += 1
        if call_count >= 2:
            # Cancel after the first set has run
            raise asyncio.CancelledError
        # First call: return immediately so the set runs

    monkeypatch.setattr(asyncio, "sleep", fast_sleep)

    with pytest.raises(asyncio.CancelledError):
        await heartbeat_loop(redis_client, uid)

    # Key should be refreshed to 60s after the first iteration
    ttl = await redis_client.ttl(presence_key(uid))
    assert ttl > 1
    assert sleep_calls[0] == 30
    await redis_client.delete(presence_key(uid))
