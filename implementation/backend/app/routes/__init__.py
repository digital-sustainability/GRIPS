from app.routes.api import router as api_router
from app.routes.analyses import router as analyses_router
from app.routes.rows import router as rows_router
from app.routes.prompt_templates import router as prompt_templates_router
from app.routes.chunks import router as chunks_router
from app.routes.auth import router as auth_router
from app.routes.users import router as users_router
from app.routes.sectors import router as sectors_router
from app.routes.experiments import router as experiments_router

__all__ = [
    "api_router",
    "analyses_router",
    "rows_router",
    "prompt_templates_router",
    "chunks_router",
    "auth_router",
    "users_router",
    "sectors_router",
    "experiments_router",
]
