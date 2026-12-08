from __future__ import annotations

from app.dependencies import (
    get_current_user_id,
    get_current_user,
    get_user_claims,
    create_access_token,
    create_refresh_token,
    decode_token,
)


def is_current_user_admin(claims: dict) -> bool:
    return claims.get("is_admin", False)


__all__ = [
    "get_current_user_id",
    "get_current_user",
    "get_user_claims",
    "is_current_user_admin",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
]
