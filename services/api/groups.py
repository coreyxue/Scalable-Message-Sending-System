"""
Group management — all groups are public.

GET  /groups              → list every group (name, member_count, created_by)
POST /groups              → create a group {name}; creator auto-joined
POST /groups/:id/join     → join a group; idempotent
GET  /groups/:id/members  → list members of a group
"""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from services.api.deps import get_db, get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()


class CreateGroupRequest(BaseModel):
    name: str


@router.get("")
async def list_groups(db=Depends(get_db), user_id: str = Depends(get_current_user)):
    """List every group with member count. Visible to all authenticated users."""
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("""
                SELECT s.id, s.name, s.created_by, u.username,
                       COUNT(sm.user_id) AS member_count
                FROM sessions s
                JOIN users u ON u.id = s.created_by
                LEFT JOIN session_members sm ON sm.session_id = s.id
                WHERE s.type = 'group'
                GROUP BY s.id, s.name, s.created_by, u.username
                ORDER BY s.created_at DESC
            """)
            rows = await cur.fetchall()
    return [
        {
            "id": r[0],
            "name": r[1],
            "created_by": r[2],
            "created_by_username": r[3],
            "member_count": r[4],
        }
        for r in rows
    ]


@router.post("", status_code=201)
async def create_group(
    body: CreateGroupRequest,
    db=Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """Create a new group. Creator is automatically added as the first member."""
    session_id = str(uuid.uuid4())
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO sessions (id, type, name, created_by) VALUES (%s, 'group', %s, %s)",
                (session_id, body.name, user_id),
            )
            await cur.execute(
                "INSERT INTO session_members (session_id, user_id) VALUES (%s, %s)",
                (session_id, user_id),
            )
    logger.info("user %s created group %s (%s)", user_id, session_id, body.name)
    return {"id": session_id, "name": body.name}


@router.post("/{group_id}/join", status_code=200)
async def join_group(
    group_id: str,
    db=Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """Join a group. Idempotent — no-op if the user is already a member."""
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            # Verify group exists
            await cur.execute(
                "SELECT id FROM sessions WHERE id = %s AND type = 'group'", (group_id,)
            )
            if not await cur.fetchone():
                raise HTTPException(status_code=404, detail="group not found")

            # INSERT IGNORE makes this idempotent
            await cur.execute(
                "INSERT IGNORE INTO session_members (session_id, user_id) VALUES (%s, %s)",
                (group_id, user_id),
            )
    logger.info("user %s joined group %s", user_id, group_id)
    return {"session_id": group_id, "user_id": user_id}


@router.get("/{group_id}/members")
async def list_group_members(
    group_id: str,
    db=Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """List all members of a group."""
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT id FROM sessions WHERE id = %s AND type = 'group'", (group_id,)
            )
            if not await cur.fetchone():
                raise HTTPException(status_code=404, detail="group not found")

            await cur.execute("""
                SELECT u.id, u.username, u.email, sm.joined_at
                FROM session_members sm
                JOIN users u ON u.id = sm.user_id
                WHERE sm.session_id = %s
                ORDER BY sm.joined_at
            """, (group_id,))
            rows = await cur.fetchall()
    return [
        {"id": r[0], "username": r[1], "email": r[2], "joined_at": r[3].isoformat() + "Z" if r[3] else None}
        for r in rows
    ]
