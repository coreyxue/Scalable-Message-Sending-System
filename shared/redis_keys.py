# Single source of truth for all Redis key and channel names.
# All services must import from here — never hardcode key strings elsewhere.


def presence_key(user_id: str) -> str:
    """STRING (TTL 60s): which gateway instance holds this user's connection."""
    return f"presence:{user_id}"


def inbox_channel(user_id: str) -> str:
    """PUB/SUB channel: gateway subscribes here to receive messages for a user."""
    return f"user:{user_id}:inbox"


def rate_limit_key(user_id: str) -> str:
    """HASH: token bucket state (tokens, last_refill) for rate limiting."""
    return f"ratelimit:{user_id}"
