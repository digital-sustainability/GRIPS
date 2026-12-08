from __future__ import annotations

import logging
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from jose import JWTError

from app.utils.exceptions import APIException

logger = logging.getLogger(__name__)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIException)
    async def handle_api_exception(request: Request, error: APIException):
        return JSONResponse(status_code=error.status_code, content=error.to_dict())

    @app.exception_handler(JWTError)
    async def handle_jwt_exception(request: Request, error: JWTError):
        return JSONResponse(status_code=401, content={"status": "error", "message": str(error)})

    @app.exception_handler(ValueError)
    async def handle_value_error(request: Request, error: ValueError):
        return JSONResponse(status_code=400, content={"status": "error", "message": str(error)})

    @app.exception_handler(Exception)
    async def handle_generic_exception(request: Request, error: Exception):
        logger.error(f"Unhandled exception: {error}", exc_info=True)
        return JSONResponse(status_code=500, content={"status": "error", "message": "An unexpected error occurred"})
