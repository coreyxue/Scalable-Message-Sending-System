import aiomysql

from shared.events import InboundMessage, StatusEvent


async def insert_message(pool: aiomysql.Pool, event: InboundMessage) -> str:
    """Insert message and return the DB-generated created_at as an ISO string."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT IGNORE INTO messages (session_id, id, sender_id, body, type)"
                " VALUES (%s, %s, %s, %s, %s)",
                (event.session_id, event.msg_id, event.sender_id, event.body, event.type),
            )
            await cur.execute(
                "SELECT created_at FROM messages WHERE session_id = %s AND id = %s",
                (event.session_id, event.msg_id),
            )
            row = await cur.fetchone()
            return row[0].isoformat() if row else ""


async def upsert_status(pool: aiomysql.Pool, event: StatusEvent) -> None:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO message_statuses (session_id, msg_id, user_id, status)"
                " VALUES (%s, %s, %s, %s)"
                " ON DUPLICATE KEY UPDATE status = VALUES(status),"
                " updated_at = CURRENT_TIMESTAMP(6)",
                (event.session_id, event.msg_id, event.user_id, event.status),
            )


async def get_session_members(pool: aiomysql.Pool, session_id: str) -> list[str]:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT user_id FROM session_members WHERE session_id = %s",
                (session_id,),
            )
            rows = await cur.fetchall()
            return [row[0] for row in rows]


async def get_username(pool: aiomysql.Pool, user_id: str) -> str | None:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT username FROM users WHERE id = %s", (user_id,))
            row = await cur.fetchone()
            return row[0] if row else None


async def get_message_sender(pool: aiomysql.Pool, session_id: str, msg_id: str) -> str | None:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT sender_id FROM messages WHERE session_id = %s AND id = %s",
                (session_id, msg_id),
            )
            row = await cur.fetchone()
            return row[0] if row else None
