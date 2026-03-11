"""
Test configuration for the api service.

Uses testcontainers to spin up a real MySQL 8.0 instance so tests run against
actual SQL, not mocks.  The container and pool are session-scoped for speed;
each test module inserts its own isolated data.

Fixture hierarchy:
  mysql_container (session) → pool (session) → alice_client / bob_client (function)
"""
from pathlib import Path
from typing import Optional

import aiomysql
import pytest
from httpx import AsyncClient, ASGITransport
from testcontainers.mysql import MySqlContainer

from services.api.main import app
from services.api.deps import get_db
from shared.jwt import sign_token

# Fixed UUIDs for the two seed users shared across all tests.
ALICE_ID = "aaaaaaaa-0000-0000-0000-000000000001"
BOB_ID   = "aaaaaaaa-0000-0000-0000-000000000002"


# ── Infrastructure ────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def mysql_container():
    """Start a MySQL 8.0 Docker container once for the whole test session."""
    with MySqlContainer("mysql:8.0", username="msg", password="msg", dbname="messaging") as c:
        yield c


@pytest.fixture
async def pool(mysql_container):
    """
    Function-scoped aiomysql pool.  The container is session-scoped so it stays
    up; reconnecting per test is cheap (a few milliseconds).  This avoids the
    event-loop mismatch that occurs when a session-scoped pool is used from a
    per-function event loop (pytest-asyncio's default).

    Schema DDL is applied on every call — CREATE TABLE uses IF NOT EXISTS, and
    CREATE INDEX errors are silently ignored because the index already exists
    after the first test.  Seed users use INSERT IGNORE for the same reason.
    """
    p = await aiomysql.create_pool(
        host=mysql_container.get_container_host_ip(),
        port=int(mysql_container.get_exposed_port(3306)),
        user="msg",
        password="msg",
        db="messaging",
        autocommit=True,
    )

    # Apply schema (idempotent: IF NOT EXISTS for tables; ignore errors for indexes)
    sql = Path("db/migrations/001_initial.sql").read_text()
    async with p.acquire() as conn:
        async with conn.cursor() as cur:
            for stmt in sql.split(";"):
                stmt = stmt.strip()
                if stmt:
                    try:
                        await cur.execute(stmt)
                    except Exception:
                        pass  # index already exists on subsequent tests

    # Seed test users (idempotent via INSERT IGNORE)
    async with p.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT IGNORE INTO users (id, username, email) VALUES (%s, %s, %s), (%s, %s, %s)",
                (ALICE_ID, "alice", "alice@example.com",
                 BOB_ID,   "bob",   "bob@example.com"),
            )

    yield p

    p.close()
    await p.wait_closed()


# ── HTTP clients ──────────────────────────────────────────────────────────────

def _make_client(pool, token: Optional[str] = None) -> AsyncClient:
    """Build an httpx AsyncClient with the DB dependency overridden."""
    app.dependency_overrides[get_db] = lambda: pool
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers=headers,
    )


@pytest.fixture
async def client(pool):
    """Unauthenticated HTTP client (no Authorization header)."""
    async with _make_client(pool) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
async def alice_client(pool):
    """HTTP client with a valid JWT for Alice."""
    async with _make_client(pool, sign_token(ALICE_ID)) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
async def bob_client(pool):
    """HTTP client with a valid JWT for Bob."""
    async with _make_client(pool, sign_token(BOB_ID)) as c:
        yield c
    app.dependency_overrides.clear()
