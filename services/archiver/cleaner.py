"""
Deletes archived message rows from MySQL.

Removes both `messages` and `message_statuses` rows for each archived ID.
Operates per session_id to stay within indexed key ranges.
"""
import logging
from collections import defaultdict

logger = logging.getLogger(__name__)


async def delete_batch(pool, msg_ids: list[str]) -> None:
    """Delete all messages (and their statuses) with the given IDs."""
    if not msg_ids:
        return

    placeholders = ",".join(["%s"] * len(msg_ids))
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                f"DELETE FROM message_statuses WHERE msg_id IN ({placeholders})",
                msg_ids,
            )
            await cur.execute(
                f"DELETE FROM messages WHERE id IN ({placeholders})",
                msg_ids,
            )
    logger.info("Deleted %d messages from MySQL", len(msg_ids))
