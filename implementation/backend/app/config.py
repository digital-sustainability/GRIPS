from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── App ───────────────────────────────────────────────────────────────────
    SECRET_KEY: str = "dev-secret-key-change-in-production"
    DATABASE_URL: str = "sqlite:////app/data/app.db"
    DEBUG: bool = False

    # ── Auth / JWT ────────────────────────────────────────────────────────────
    JWT_SECRET_KEY: str = "jwt-secret-key-change-in-production"
    JWT_ACCESS_TOKEN_EXPIRES: int = 900      # seconds — default 15 min
    JWT_REFRESH_TOKEN_EXPIRES: int = 604800  # seconds — default 7 days
    BCRYPT_LOG_ROUNDS: int = 12
    CORS_ORIGINS: str = "*"

    # ── External services ─────────────────────────────────────────────────────
    RAG_PIPELINE_URL: str = "http://localhost:8000"
    PHOENIX_URL: str = "http://localhost:6006"

    # ── Experiments ───────────────────────────────────────────────────────────
    # Directory where the RAG pipeline writes per-run artifacts (tot tree HTML,
    # prompts, debug files). Mounted read-only from rag_pipeline/data/outputs.
    RAG_OUTPUTS_DIR: str = "/app/rag_outputs"


settings = Settings()
