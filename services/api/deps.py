"""
FastAPI dependency helpers shared across api route modules.
"""
from fastapi import Request, HTTPException, Header
from jose import JWTError

from shared.jwt import verify_token


def get_db(request: Request):
    """Yield the aiomysql pool attached to app state."""
    return request.app.state.db


async def get_current_user(authorization: str = Header(...)) -> str:
    """
    Extract and verify a Bearer JWT from the Authorization header.
    Returns the user_id on success, raises 401 on failure.
    """
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="invalid authorization header")
    token = authorization.removeprefix("Bearer ")
    try:
        return verify_token(token)
    except JWTError:
        raise HTTPException(status_code=401, detail="invalid or expired token")
