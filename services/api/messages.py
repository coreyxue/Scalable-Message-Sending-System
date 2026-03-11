"""
Message history with cursor-based pagination.

GET /sessions/:id/messages?limit=50&before=<msg_id>

Returns messages in reverse-chronological order (newest first).
Caller passes the oldest message id they have as `before` to page backwards.
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from services.api.deps import get_db, get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()

_DEFAULT_PAGE_SIZE = 50
_MAX_PAGE_SIZE = 100


def _fmt_ts(dt) -> Optional[str]:
    """Format a naive MySQL datetime as an explicit UTC ISO 8601 string."""
    return dt.isoformat() + "Z" if dt else None


@router.get("/{session_id}/messages")
async def get_message_history(
    session_id: str,
    limit: int = Query(default=_DEFAULT_PAGE_SIZE, ge=1, le=_MAX_PAGE_SIZE),
    before: Optional[str] = Query(default=None, description="Cursor: return messages older than this msg_id"),
    db=Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    Return up to `limit` messages for a session, newest first.
    The caller must be a member of the session.
    Pass `before=<msg_id>` to fetch the next page.
    """
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            # Verify caller is a member
            await cur.execute(
                "SELECT 1 FROM session_members WHERE session_id = %s AND user_id = %s",
                (session_id, user_id),
            )
            if not await cur.fetchone():
                raise HTTPException(status_code=403, detail="not a member of this session")

            if before:
                # Fetch both created_at and id of the cursor message.
                # Using (created_at, id) as a compound cursor prevents duplicate rows
                # when two messages share the same microsecond timestamp.
                await cur.execute(
                    "SELECT created_at, id FROM messages WHERE session_id = %s AND id = %s",
                    (session_id, before),
                )
                cursor_row = await cur.fetchone()
                if cursor_row is None:
                    raise HTTPException(status_code=404, detail="cursor message not found")
                cursor_ts, cursor_id = cursor_row

                await cur.execute("""
                    SELECT m.id, m.sender_id, u.username, m.body, m.type, m.created_at
                    FROM messages m
                    JOIN users u ON u.id = m.sender_id
                    WHERE m.session_id = %s
                      AND (m.created_at < %s OR (m.created_at = %s AND m.id < %s))
                    ORDER BY m.created_at DESC, m.id DESC
                    LIMIT %s
                """, (session_id, cursor_ts, cursor_ts, cursor_id, limit))
            else:
                await cur.execute("""
                    SELECT m.id, m.sender_id, u.username, m.body, m.type, m.created_at
                    FROM messages m
                    JOIN users u ON u.id = m.sender_id
                    WHERE m.session_id = %s
                    ORDER BY m.created_at DESC, m.id DESC
                    LIMIT %s
                """, (session_id, limit))

            rows = await cur.fetchall()

            # Fetch statuses for these messages
            msg_ids = [r[0] for r in rows]
            statuses: dict[str, list] = {mid: [] for mid in msg_ids}
            if msg_ids:
                placeholders = ",".join(["%s"] * len(msg_ids))
                await cur.execute(f"""
                    SELECT msg_id, user_id, status
                    FROM message_statuses
                    WHERE session_id = %s AND msg_id IN ({placeholders})
                """, [session_id] + msg_ids)
                for msg_id, uid, status in await cur.fetchall():
                    statuses[msg_id].append({"user_id": uid, "status": status})

    return [
        {
            "id": r[0],
            "sender_id": r[1],
            "sender_username": r[2],
            "body": r[3],
            "type": r[4],
            "created_at": _fmt_ts(r[5]),
            "statuses": statuses[r[0]],
        }
        for r in rows
    ]
