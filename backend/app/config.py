"""
TraceVision Configuration
~~~~~~~~~~~~~~~~~~~~~~~~~
Application settings loaded from environment variables via pydantic-settings.
Create a .env file in the backend/ directory to override defaults.
"""

import json
import os
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings
from typing import List, Optional, Union

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings with sensible defaults for local development."""

    # ── Database ──────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgrespassword@localhost:5433/tracevision"

    # ── Qdrant Vector Database ────────────────────────────────────────────
    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333
    QDRANT_URL: Optional[str] = None
    QDRANT_API_KEY: Optional[str] = None
    QDRANT_COLLECTION: str = "person_embeddings"

    # ── File Storage ──────────────────────────────────────────────────────
    UPLOAD_DIR: str = str(_ROOT_DIR / "uploads")

    # ── CORS ──────────────────────────────────────────────────────────────
    CORS_ORIGINS: Union[List[str], str] = ["http://localhost:3000", "http://localhost:5173"]

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        """Ensure PostgreSQL URLs use the asyncpg driver and asyncpg-compatible SSL params."""
        if isinstance(v, str):
            if v.startswith("postgres://"):
                v = v.replace("postgres://", "postgresql+asyncpg://", 1)
            elif v.startswith("postgresql://") and "+asyncpg" not in v:
                v = v.replace("postgresql://", "postgresql+asyncpg://", 1)
            # asyncpg uses 'ssl=require' instead of libpq's 'sslmode=require' and does not support 'channel_binding'
            v = v.replace("sslmode=require", "ssl=require")
            v = v.replace("&channel_binding=require", "").replace("?channel_binding=require&", "?").replace("?channel_binding=require", "")
        return v

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Union[List[str], str]) -> List[str]:
        """Support comma-separated strings or JSON arrays for CORS_ORIGINS."""
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    # ── App Metadata ──────────────────────────────────────────────────────
    APP_TITLE: str = "TraceVision API"
    APP_VERSION: str = "0.1.0"

    model_config = {
        "env_file": [str(_BACKEND_DIR / ".env"), str(_ROOT_DIR / ".env"), ".env"],
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
        "extra": "ignore",
    }


# Singleton settings instance
settings = Settings()
