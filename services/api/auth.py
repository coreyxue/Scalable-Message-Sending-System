"""
Mock SSO — no real identity provider.

GET  /sso/users        → list all seed users (for the login picker UI)
POST /sso/login        → body: {user_id} → returns {token}
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from shared.jwt import sign_token
from services.api.deps import get_db

logger = logging.getLogger(__name__)
router = APIRouter()


class LoginRequest(BaseModel):
    user_id: str


class LoginResponse(BaseModel):
    token: str
    user_id: str
    username: str


@router.get("/users")
async def list_sso_users(db=Depends(get_db)):
    """Return all users so the UI can show a login picker."""
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT id, username, email FROM users ORDER BY username")
            rows = await cur.fetchall()
    return [{"id": r[0], "username": r[1], "email": r[2]} for r in rows]


@router.post("/login", response_model=LoginResponse)
async def sso_login(body: LoginRequest, db=Depends(get_db)):
    """Issue a JWT for the requested user_id (no password needed — mock SSO)."""
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT id, username FROM users WHERE id = %s", (body.user_id,)
            )
            row = await cur.fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="user not found")

    user_id, username = row
    token = sign_token(user_id)
    logger.info("issued token for user %s (%s)", user_id, username)
    return LoginResponse(token=token, user_id=user_id, username=username)
