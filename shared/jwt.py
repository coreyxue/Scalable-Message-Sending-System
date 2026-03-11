from datetime import datetime, timezone, timedelta
from typing import Optional

from jose import jwt, JWTError

from shared.config import settings


def sign_token(user_id: str) -> str:
    """Return a signed JWT containing the user_id claim."""
    expire = datetime.now(timezone.utc) + timedelta(seconds=settings.jwt_expire_seconds)
    payload = {"sub": user_id, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def verify_token(token: str) -> str:
    """Verify the JWT and return the user_id, or raise JWTError on failure."""
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    user_id: Optional[str] = payload.get("sub")
    if user_id is None:
        raise JWTError("missing sub claim")
    return user_id
