import time

from shared.config import settings
from shared.redis_keys import rate_limit_key

_LUA_SCRIPT = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])

local vals = redis.call('HMGET', key, 'tokens', 'last_refill')
local tokens = tonumber(vals[1])
local last_refill = tonumber(vals[2])

if tokens == nil then
    tokens = capacity
    last_refill = now
end

local elapsed = now - last_refill
local refill = elapsed * refill_rate
tokens = math.min(capacity, tokens + refill)

if tokens >= 1 then
    tokens = tokens - 1
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
    return 1
else
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
    return 0
end
"""


async def consume_token(redis, user_id: str) -> bool:
    now = time.time()
    result = await redis.eval(
        _LUA_SCRIPT,
        1,
        rate_limit_key(user_id),
        settings.rate_limit_capacity,
        settings.rate_limit_refill_rate,
        now,
    )
    return result == 1
