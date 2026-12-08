from __future__ import annotations

import logging
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
import requests as _requests

from app.database import get_db
from app.dependencies import get_current_user_id, require_admin

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["api"])

# ── Public endpoints ──────────────────────────────────────────────────────────

@router.get("/ping")
def ping() -> dict:
    return {"status": "success", "message": "pong", "timestamp": datetime.utcnow().isoformat()}


@router.get("/health")
def health() -> dict:
    return {"status": "healthy", "service": "Super Fancy RAG System Backend", "timestamp": datetime.utcnow().isoformat()}


@router.get("/")
def index() -> dict:
    return {
        "message": "Super Fancy RAG System API",
        "version": "1.0.0",
        "endpoints": {
            "/api/ping": "Ping endpoint",
            "/api/health": "Health check endpoint",
            "/api/auth/login": "Login with username/password",
            "/api/auth/refresh": "Refresh access token",
            "/api/auth/me": "Get current user info",
            "/api/users": "User management endpoints (admin only)",
            "/api/sectors": "List available sectors",
            "/api/prompt-templates": "User prompt templates",
            "/api/analyses/start": "Start a new analysis",
            "/api/analyses": "List analyses for current user",
        },
    }


# ── Dev / smoke-test guards ───────────────────────────────────────────────────

@router.get("/protected")
def protected_route(user_id: int = Depends(get_current_user_id), db=Depends(get_db)) -> dict:
    from app.models.user import User
    user = db.get(User, user_id)
    if not user:
        return JSONResponse(status_code=404, content={"status": "error", "message": "User not found"})
    return {
        "status": "success",
        "message": "Access granted to protected resource",
        "data": {"user_id": user_id, "username": user.username, "is_admin": user.is_admin, "email": user.email},
    }


@router.get("/admin")
def admin_only_route(user=Depends(require_admin)) -> dict:
    return {"status": "success", "message": "Access granted to admin resource", "data": {"admin_username": user.username, "admin_email": user.email}}


# ── Pipeline config / reference data ─────────────────────────────────────────

@router.get("/pipeline-config-schema")
def get_pipeline_config_schema(_uid: int = Depends(get_current_user_id)) -> dict:
    try:
        from app.config import settings
        resp = _requests.get(f"{settings.RAG_PIPELINE_URL}/config-schema", timeout=5)
        resp.raise_for_status()
        params = resp.json().get("params", [])
    except Exception as e:
        logger.warning(f"Could not fetch pipeline config schema: {e}")
        params = []
    return {"status": "success", "data": {"params": params}}


@router.get("/openrouter-models")
def get_openrouter_models(_uid: int = Depends(get_current_user_id)) -> dict:
    from app.services.rag_pipeline import get_openrouter_models as _fetch_models
    try:
        models = _fetch_models()
    except Exception as e:
        logger.warning("Could not fetch OpenRouter models: %s", e)
        models = []
    return {"status": "success", "data": {"models": models}}


@router.post("/clean-output")
def clean_output(rows: list[dict], _uid: int = Depends(get_current_user_id)) -> list[dict]:
    """Forward rows to the RAG pipeline's /clean-output endpoint to strip internal Chunk references."""
    from app.config import settings
    try:
        resp = _requests.post(
            f"{settings.RAG_PIPELINE_URL}/clean-output",
            json=rows,
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.warning("clean-output pipeline call failed: %s", e)
        raise HTTPException(status_code=502, detail=f"Pipeline clean-output failed: {e}")


