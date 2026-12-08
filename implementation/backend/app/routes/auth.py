from __future__ import annotations

import base64
import io
from datetime import datetime

import pyotp
import qrcode
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.dependencies import (
    create_access_token,
    create_refresh_token,
    create_2fa_challenge_token,
    decode_2fa_challenge_token,
    decode_token,
    get_current_user,
    get_current_user_id,
    _extract_bearer,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class Verify2FARequest(BaseModel):
    challenge_token: str
    totp_code: str


class TOTPCodeRequest(BaseModel):
    totp_code: str


def _issue_tokens(user: User) -> dict:
    additional_claims = {"is_admin": user.is_admin, "email": user.email}
    access_token = create_access_token(user.id, additional_claims)
    refresh_token = create_refresh_token(user.id)
    return {
        "status": "success",
        "message": "Login successful",
        "data": {
            "user": user.to_dict(),
            "access_token": access_token,
            "refresh_token": refresh_token,
        },
    }


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict:
    username = body.username
    password = body.password

    if not username or not password:
        return JSONResponse(status_code=400, content={"status": "error", "message": "Username and password are required"})

    user = db.query(User).filter_by(username=username).first()
    if not user:
        return JSONResponse(status_code=401, content={"status": "error", "message": "Invalid username or password"})
    if not user.is_active:
        return JSONResponse(status_code=401, content={"status": "error", "message": "Account is deactivated"})
    if not user.check_password(password):
        return JSONResponse(status_code=401, content={"status": "error", "message": "Invalid username or password"})

    if user.is_2fa_enabled:
        challenge_token = create_2fa_challenge_token(user.id)
        return {"status": "2fa_required", "data": {"challenge_token": challenge_token}}

    return _issue_tokens(user)


@router.post("/verify-2fa")
def verify_2fa(body: Verify2FARequest, db: Session = Depends(get_db)) -> dict:
    user_id = decode_2fa_challenge_token(body.challenge_token)

    user = db.get(User, user_id)
    if not user or not user.is_active:
        return JSONResponse(status_code=401, content={"status": "error", "message": "Invalid session"})

    if not user.is_2fa_enabled or not user.totp_secret:
        return JSONResponse(status_code=400, content={"status": "error", "message": "2FA is not enabled for this account"})

    totp = pyotp.TOTP(user.totp_secret)
    if not totp.verify(body.totp_code, valid_window=1):
        return JSONResponse(status_code=401, content={"status": "error", "message": "Invalid authentication code"})

    return _issue_tokens(user)


@router.post("/2fa/setup")
def setup_2fa(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if user.is_2fa_enabled:
        # Regenerating the secret here would invalidate the user's existing
        # authenticator and lock them out at next login.
        return JSONResponse(status_code=400, content={"status": "error", "message": "2FA is already enabled"})

    if user.totp_secret:
        secret = user.totp_secret
    else:
        secret = pyotp.random_base32()
        user.totp_secret = secret
        db.commit()

    totp = pyotp.TOTP(secret)
    provisioning_uri = totp.provisioning_uri(name=user.email, issuer_name="GRIPS")

    img = qrcode.make(provisioning_uri)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    qr_base64 = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return {
        "status": "success",
        "data": {
            "secret": secret,
            "qr_code": f"data:image/png;base64,{qr_base64}",
            "provisioning_uri": provisioning_uri,
        },
    }


@router.post("/2fa/confirm")
def confirm_2fa(body: TOTPCodeRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if not user.totp_secret:
        return JSONResponse(status_code=400, content={"status": "error", "message": "Call /2fa/setup first"})

    totp = pyotp.TOTP(user.totp_secret)
    if not totp.verify(body.totp_code, valid_window=1):
        return JSONResponse(status_code=400, content={"status": "error", "message": "Invalid authentication code"})

    user.is_2fa_enabled = True
    db.commit()

    return {"status": "success", "message": "Two-factor authentication enabled", "data": {"user": user.to_dict()}}


@router.post("/2fa/disable")
def disable_2fa() -> JSONResponse:
    return JSONResponse(status_code=403, content={"status": "error", "message": "2FA cannot be disabled"})


@router.post("/refresh")
def refresh(authorization: str = Header(...), db: Session = Depends(get_db)) -> dict:
    token = _extract_bearer(authorization)
    payload = decode_token(token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Refresh token required")

    user_id = int(payload["sub"])
    user = db.get(User, user_id)
    if not user:
        return JSONResponse(status_code=404, content={"status": "error", "message": "User not found"})
    if not user.is_active:
        return JSONResponse(status_code=401, content={"status": "error", "message": "Account is deactivated"})

    additional_claims = {"is_admin": user.is_admin, "email": user.email}
    access_token = create_access_token(user.id, additional_claims)

    return {"status": "success", "data": {"access_token": access_token}}


@router.get("/me")
def get_me(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        return JSONResponse(status_code=404, content={"status": "error", "message": "User not found"})
    return {"status": "success", "data": {"user": user.to_dict(include_timestamps=True)}}


@router.post("/logout")
def logout(user_id: int = Depends(get_current_user_id)) -> dict:
    return {"status": "success", "message": "Logout successful. Please remove tokens from client storage."}
