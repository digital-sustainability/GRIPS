"""FastAPI dependency functions for auth and DB access"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.user import User

from fastapi import Depends, Header, HTTPException
from jose import jwt, JWTError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db


# ── Token helpers ────────────────────────────────────────────────────────────

ALGORITHM = "HS256"


def create_access_token(user_id: int, additional_claims: dict | None = None) -> str:
    expires = datetime.now(timezone.utc) + timedelta(seconds=settings.JWT_ACCESS_TOKEN_EXPIRES)
    payload = {
        "sub": str(user_id),
        "exp": expires,
        "type": "access",
        **(additional_claims or {}),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=ALGORITHM)


def create_2fa_challenge_token(user_id: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(seconds=300)  # 5 minutes
    payload = {
        "sub": str(user_id),
        "exp": expires,
        "type": "2fa_challenge",
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=ALGORITHM)


def decode_2fa_challenge_token(token: str) -> int:
    """Decode a 2FA challenge token and return the user_id. Raises HTTPException on failure."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError as e:
        raise HTTPException(status_code=401, detail=f"Invalid or expired challenge token: {e}")
    if payload.get("type") != "2fa_challenge":
        raise HTTPException(status_code=401, detail="Invalid token type")
    return int(payload["sub"])


def create_refresh_token(user_id: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(seconds=settings.JWT_REFRESH_TOKEN_EXPIRES)
    payload = {
        "sub": str(user_id),
        "exp": expires,
        "type": "refresh",
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    """Decode and validate a JWT. Raises HTTPException on failure."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {e}")


# ── Auth dependencies ─────────────────────────────────────────────────────────

def _extract_bearer(authorization: str) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    return authorization[len("Bearer "):]


def get_current_user_id(authorization: str = Header(...)) -> int:
    token = _extract_bearer(authorization)
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Access token required")
    return int(payload["sub"])


def get_current_user(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> User:
    from app.models.user import User
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=401, detail="Account is deactivated")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return user


def get_user_claims(authorization: str = Header(...)) -> dict:
    token = _extract_bearer(authorization)
    payload = decode_token(token)
    return {
        "is_admin": payload.get("is_admin", False),
        "email": payload.get("email"),
    }
