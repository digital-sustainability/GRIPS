"""User management routes (admin only)"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db
from app.dependencies import require_admin, get_current_user
from app.models.user import User
from app.models.analysis import Analysis
from app.models.user_prompt_template import UserPromptTemplate
from app.utils import (
    ValidationError, ResourceNotFoundError, DuplicateResourceError, DatabaseError,
    validate_required_fields, validate_email, validate_password_strength,
    validate_username, validate_boolean_field,
)

router = APIRouter(prefix="/api/users", tags=["users"])


class UserCreateRequest(BaseModel):
    username: str
    email: str
    password: str
    is_admin: bool = False
    is_active: bool = True


class UserUpdateRequest(BaseModel):
    username: str | None = None
    email: str | None = None
    password: str | None = None
    is_admin: bool | None = None
    is_active: bool | None = None


@router.get("")
def list_users(
    active_only: bool = Query(False),
    admin_only: bool = Query(False),
    _admin=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(User)
    if active_only:
        query = query.filter_by(is_active=True)
    if admin_only:
        query = query.filter_by(is_admin=True)
    users = query.all()
    return {"status": "success", "data": {"users": [u.to_dict(include_timestamps=True) for u in users], "count": len(users)}}


@router.get("/{user_id}")
def get_user(user_id: int, _admin=Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise ResourceNotFoundError(f"User with ID {user_id} not found")
    return {"status": "success", "data": {"user": user.to_dict(include_timestamps=True)}}


@router.post("")
def create_user(body: UserCreateRequest, _admin=Depends(require_admin), db: Session = Depends(get_db)) -> JSONResponse:
    # Pydantic already enforces required fields and types; still run existing validators
    body_data = body.model_dump()

    validate_username(body.username)
    validate_email(body.email)
    validate_password_strength(body.password)
    validate_boolean_field(body_data, "is_admin")
    validate_boolean_field(body_data, "is_active")

    if db.query(User).filter_by(username=body.username).first():
        raise DuplicateResourceError(f'Username "{body.username}" already exists')
    if db.query(User).filter_by(email=body.email).first():
        raise DuplicateResourceError(f'Email "{body.email}" already exists')

    new_user = User(
        username=body.username,
        email=body.email,
        is_admin=body.is_admin,
        is_active=body.is_active,
    )
    new_user.set_password(body.password)

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        return JSONResponse(status_code=201, content={"status": "success", "message": "User created successfully", "data": {"user": new_user.to_dict(include_timestamps=True)}})
    except Exception as e:
        db.rollback()
        raise DatabaseError(f"Failed to create user: {e}")


@router.put("/{user_id}")
def update_user(user_id: int, body: UserUpdateRequest, _admin=Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise ResourceNotFoundError(f"User with ID {user_id} not found")

    body_data = body.model_dump(exclude_unset=True)
    if not body_data:
        raise ValidationError("No data provided")

    validate_boolean_field(body_data, "is_admin")
    validate_boolean_field(body_data, "is_active")

    if "username" in body_data:
        validate_username(body_data["username"])
        existing = db.query(User).filter_by(username=body_data["username"]).first()
        if existing and existing.id != user_id:
            raise DuplicateResourceError(f'Username "{body_data["username"]}" already exists')
        user.username = body_data["username"]

    if "email" in body_data:
        validate_email(body_data["email"])
        existing = db.query(User).filter_by(email=body_data["email"]).first()
        if existing and existing.id != user_id:
            raise DuplicateResourceError(f'Email "{body_data["email"]}" already exists')
        user.email = body_data["email"]

    if "password" in body_data:
        validate_password_strength(body_data["password"])
        user.set_password(body_data["password"])

    if "is_admin" in body_data:
        user.is_admin = body_data["is_admin"]
    if "is_active" in body_data:
        user.is_active = body_data["is_active"]

    try:
        db.commit()
        db.refresh(user)
        return {"status": "success", "message": "User updated successfully", "data": {"user": user.to_dict(include_timestamps=True)}}
    except Exception as e:
        db.rollback()
        raise DatabaseError(f"Failed to update user: {e}")


@router.delete("/{user_id}")
def delete_user(user_id: int, current_user=Depends(get_current_user), _admin=Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    if current_user.id == user_id:
        raise ValidationError("Cannot delete your own account")

    user = db.get(User, user_id)
    if not user:
        raise ResourceNotFoundError(f"User with ID {user_id} not found")

    username = user.username
    try:
        for analysis in db.query(Analysis).filter_by(user_id=user_id).all():
            db.delete(analysis)
        db.query(UserPromptTemplate).filter_by(user_id=user_id).delete()
        db.delete(user)
        db.commit()
        return {"status": "success", "message": f'User "{username}" deleted successfully'}
    except Exception as e:
        db.rollback()
        raise DatabaseError(f"Failed to delete user: {e}")
