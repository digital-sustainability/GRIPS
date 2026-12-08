"""Utility functions and dependencies"""
from .exceptions import (
    APIException,
    ValidationError,
    ResourceNotFoundError,
    DuplicateResourceError,
    UnauthorizedError,
    ForbiddenError,
    DatabaseError,
)
from .validators import (
    validate_required_fields,
    validate_email,
    validate_password_strength,
    validate_username,
    validate_boolean_field,
)
from .error_handlers import register_error_handlers
from app.dependencies import (
    get_current_user,
    get_current_user_id,
    get_user_claims,
    require_admin,
)

# backward-compat alias
admin_required = require_admin

__all__ = [
    'admin_required',
    'require_admin',
    'get_current_user',
    'get_current_user_id',
    'get_user_claims',
    'APIException',
    'ValidationError',
    'ResourceNotFoundError',
    'DuplicateResourceError',
    'UnauthorizedError',
    'ForbiddenError',
    'DatabaseError',
    'validate_required_fields',
    'validate_email',
    'validate_password_strength',
    'validate_username',
    'validate_boolean_field',
    'register_error_handlers',
]
