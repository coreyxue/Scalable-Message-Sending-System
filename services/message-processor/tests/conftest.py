"""
Shared fixtures for message-processor tests.

Infrastructure fixtures connect to the already-running Docker containers
(MySQL on localhost:3306, Redis on localhost:6379).
"""
import pytest
import aiomysql
import redis.asyncio as aioredis

ALICE_ID   = "11111111-0000-0000-0000-000000000001"
BOB_ID     = "11111111-0000-0000-0000-000000000002"
SESSION_ID = "cccccccc-0000-0000-0000-000000000001"

MYSQL_HOST     = "localhost"
MYSQL_PORT     = 3306
MYSQL_USER     = "msg"
MYSQL_PASSWORD = "msg"
MYSQL_DB       = "messaging"

REDIS_URL = "redis://localhost:6379"


@pytest.fixture
async def redis_client():
    """Real Redis client pointing at the Docker container."""
    r = aioredis.from_url(REDIS_URL, decode_responses=True)
    yield r
    await r.aclose()


@pytest.fixture
async def db_pool():
    """Real aiomysql pool pointing at the Docker container."""
    pool = await aiomysql.create_pool(
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        db=MYSQL_DB,
        charset="utf8mb4",
        autocommit=True,
        minsize=1,
        maxsize=3,
    )
    yield pool
    pool.close()
    await pool.wait_closed()


@pytest.fixture
async def seeded_session(db_pool):
    """Ensure the test session and its two members exist; clean up after."""
    async with db_pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT IGNORE INTO sessions (id, type, created_by) VALUES (%s, 'direct', %s)",
                (SESSION_ID, ALICE_ID),
            )
            await cur.execute(
                "INSERT IGNORE INTO session_members (session_id, user_id) VALUES (%s, %s)",
                (SESSION_ID, ALICE_ID),
            )
            await cur.execute(
                "INSERT IGNORE INTO session_members (session_id, user_id) VALUES (%s, %s)",
                (SESSION_ID, BOB_ID),
            )
    yield
    async with db_pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "DELETE FROM message_statuses WHERE session_id = %s", (SESSION_ID,)
            )
            await cur.execute(
                "DELETE FROM messages WHERE session_id = %s", (SESSION_ID,)
            )
