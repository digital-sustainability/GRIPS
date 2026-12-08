from __future__ import annotations

# admin_required is now Depends(require_admin) from app.dependencies
from app.dependencies import require_admin as admin_required  # noqa: F401
