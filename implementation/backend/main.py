import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine, Base, SessionLocal
from app.utils.error_handlers import register_error_handlers

logging.basicConfig(level=logging.DEBUG if settings.DEBUG else logging.INFO)
logger = logging.getLogger(__name__)


_SEED_SECTORS = [
    ("produktuebergreifende_kriterien", "Produktübergreifende Kriterien"),
    ("bau_areal", "Bau Areal"),
    ("strom", "Strom"),
    ("it_software", "IT Software"),
    ("gruenraeume", "Grünräume"),
    ("papier_und_schreibwaren", "Papier und Schreibwaren"),
    ("ernaehrung", "Ernährung"),
    ("moebel", "Möbel"),
    ("strassenverkehr", "Strassenverkehr"),
    ("druckdienstleistungen", "Druckdienstleistungen"),
    ("beleuchtung_und_elektrische_geraete", "Beleuchtung und elektrische Geräte"),
    ("kommunikations_und_informationstechnik", "Kommunikations- und Informationstechnik (inkl. Medientechnik) - Produkte, Geräte und Dienstleistungen"),
    ("bau_hochbau", "Bau Hochbau"),
    ("bau_tiefbau_und_infrastruktur", "Bau Tiefbau und Infrastruktur"),
]


def _seed_db():
    """Create default admin user and prompt templates on first run."""
    from app.models.user import User
    from app.models.prompt_template import PromptTemplate
    from app.models.user_prompt_template import UserPromptTemplate
    from app.models.sector import Sector  # noqa: F401 — registers table with Base

    db = SessionLocal()
    try:
        # Seed admin user
        admin_password = os.getenv("ADMIN_PASS")
        if admin_password and not db.query(User).filter_by(username="admin").first():
            admin = User(username="admin", email="admin@example.com", is_admin=True, is_active=True)
            admin.set_password(admin_password)
            db.add(admin)
            db.flush()
            logger.info("Created default admin user")

        # Seed default prompt template
        if not db.query(PromptTemplate).first():
            default_template = PromptTemplate(
                id="default-rag-prompt",
                name="Default RAG Prompt",
                text=(
                    "You are an expert in sustainable procurement. "
                    "Generate comprehensive sustainability criteria for public procurement in the given sector. "
                    "Focus on measurable, verifiable criteria that cover environmental, social, and governance aspects."
                ),
            )
            db.add(default_template)
            db.flush()
            logger.info("Created default prompt template")

        # Seed sectors
        existing_sector_ids = {s.id for s in db.query(Sector).all()}
        for sector_id, sector_name in _SEED_SECTORS:
            if sector_id not in existing_sector_ids:
                db.add(Sector(id=sector_id, name=sector_name))
        db.commit()

        # Give existing users copies of any new default templates
        templates = db.query(PromptTemplate).all()
        users = db.query(User).all()
        for user in users:
            new_uts = UserPromptTemplate.initialize_user_templates(db, user.id, templates)
            for ut in new_uts:
                db.add(ut)
        db.commit()

    except Exception as e:
        db.rollback()
        logger.error(f"Seeding failed: {e}")
    finally:
        db.close()


def _migrate_db():
    """Add new columns to existing tables that create_all won't alter."""
    from sqlalchemy import text
    migrations = [
        "ALTER TABLE users ADD COLUMN totp_secret VARCHAR(32)",
        "ALTER TABLE users ADD COLUMN is_2fa_enabled BOOLEAN NOT NULL DEFAULT 0",
        "ALTER TABLE analysis_output_rows ADD COLUMN chunk_ids JSON",
    ]
    with engine.connect() as conn:
        for stmt in migrations:
            try:
                conn.execute(text(stmt))
                conn.commit()
            except Exception:
                # Column already exists — safe to ignore
                pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup — import all models so create_all sees them
    import app.models.sector  # noqa: F401
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created")
    _migrate_db()
    _seed_db()
    yield
    # Shutdown (nothing to clean up)


app = FastAPI(title="Super Fancy RAG System Backend", lifespan=lifespan)

# CORS
origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Error handlers
register_error_handlers(app)

# Routers
from app.routes import (  # noqa: E402
    api_router,
    analyses_router,
    rows_router,
    prompt_templates_router,
    chunks_router,
    auth_router,
    users_router,
    sectors_router,
    experiments_router,
)
app.include_router(api_router)
app.include_router(analyses_router)
app.include_router(rows_router)
app.include_router(prompt_templates_router)
app.include_router(chunks_router)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(sectors_router)
app.include_router(experiments_router)
