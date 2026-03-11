"""
Batch-reads old messages from MySQL.

Yields lists of row dicts in chunks of BATCH_SIZE.
Rows are ordered by (session_id, created_at) so the GCS output is
deterministic and GCS objects cluster by session.
"""
import logging
from typing import AsyncIterator

logger = logging.getLogger(__name__)

BATCH_SIZE = 1000


async def iter_old_messages(pool, older_than_days: int) -> AsyncIterator[list[dict]]:
    """Yield batches of message rows older than `older_than_days` days."""
    last_session_id = ""
    last_id = ""

    while True:
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT m.session_id, m.id, m.sender_id, m.body, m.type, m.created_at
                    FROM messages m
                    WHERE m.created_at < NOW() - INTERVAL %s DAY
                      AND (m.session_id > %s OR (m.session_id = %s AND m.id > %s))
                    ORDER BY m.session_id, m.id
                    LIMIT %s
                    """,
                    (older_than_days, last_session_id, last_session_id, last_id, BATCH_SIZE),
                )
                rows = await cur.fetchall()

        if not rows:
            return

        batch = [
            {
                "session_id": r[0],
                "id": r[1],
                "sender_id": r[2],
                "body": r[3],
                "type": r[4],
                "created_at": r[5].isoformat() + "Z",
            }
            for r in rows
        ]

        last_session_id = rows[-1][0]
        last_id = rows[-1][1]

        yield batch
