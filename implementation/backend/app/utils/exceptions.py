from __future__ import annotations


class APIException(Exception):
    status_code: int = 500
    message: str = "An error occurred"

    def __init__(self, message: str | None = None, status_code: int | None = None, payload: dict | None = None) -> None:
        super().__init__()
        if message is not None:
            self.message = message
        if status_code is not None:
            self.status_code = status_code
        self.payload = payload

    def to_dict(self) -> dict:
        rv = dict(self.payload or ())
        rv["status"] = "error"
        rv["message"] = self.message
        return rv


class ValidationError(APIException):
    status_code = 400
    message = "Validation error"


class ResourceNotFoundError(APIException):
    status_code = 404
    message = "Resource not found"


class DuplicateResourceError(APIException):
    status_code = 409
    message = "Resource already exists"


class UnauthorizedError(APIException):
    status_code = 401
    message = "Unauthorized"


class ForbiddenError(APIException):
    status_code = 403
    message = "Forbidden"


class DatabaseError(APIException):
    status_code = 500
    message = "Database error occurred"
