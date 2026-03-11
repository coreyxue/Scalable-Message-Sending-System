"""
Session management for 1-on-1 (direct) conversations.

POST /sessions/direct       → open or retrieve a DM session between two users
GET  /sessions/:id/members  → list members (works for both direct and group)
"""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from services.api.deps import get_db, get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()


class DirectSessionRequest(BaseModel):
    other_user_id: str


@router.post("/direct", status_code=200)
async def get_or_create_direct_session(
    body: DirectSessionRequest,
    db=Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """
    Return an existing DM session between the caller and other_user_id,
    or create one if it doesn't exist yet.
    """
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            # Find an existing direct session that contains exactly these two users
            await cur.execute("""
                SELECT sm1.session_id
                FROM session_members sm1
                JOIN session_members sm2 ON sm1.session_id = sm2.session_id
                JOIN sessions s         ON s.id = sm1.session_id
                WHERE sm1.user_id = %s
                  AND sm2.user_id = %s
                  AND s.type = 'direct'
                LIMIT 1
            """, (user_id, body.other_user_id))
            existing = await cur.fetchone()

            if existing:
                return {"session_id": existing[0], "created": False}

            # No existing session — create one
            session_id = str(uuid.uuid4())
            await cur.execute(
                "INSERT INTO sessions (id, type, created_by) VALUES (%s, 'direct', %s)",
                (session_id, user_id),
            )
            await cur.execute(
                "INSERT INTO session_members (session_id, user_id) VALUES (%s, %s)",
                (session_id, user_id),
            )
            await cur.execute(
                "INSERT INTO session_members (session_id, user_id) VALUES (%s, %s)",
                (session_id, body.other_user_id),
            )

    logger.info("created direct session %s between %s and %s", session_id, user_id, body.other_user_id)
    return {"session_id": session_id, "created": True}


@router.get("/{session_id}/members")
async def list_session_members(
    session_id: str,
    db=Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """List members of any session (direct or group)."""
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT id FROM sessions WHERE id = %s", (session_id,))
            if not await cur.fetchone():
                raise HTTPException(status_code=404, detail="session not found")

            await cur.execute("""
                SELECT u.id, u.username, u.email, sm.joined_at
                FROM session_members sm
                JOIN users u ON u.id = sm.user_id
                WHERE sm.session_id = %s
                ORDER BY sm.joined_at
            """, (session_id,))
            rows = await cur.fetchall()
    return [
        {"id": r[0], "username": r[1], "email": r[2], "joined_at": r[3].isoformat() + "Z" if r[3] else None}
        for r in rows
    ]
