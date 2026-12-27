"""Configuración del backend FastAPI para sst-protegerips."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv(override=False)


@dataclass(frozen=True)
class Settings:
    pg_host: str = os.getenv("PGHOST", "db")
    pg_port: str = os.getenv("PGPORT", "5432")
    pg_database: str = os.getenv("PGDATABASE", "sst_protegerips")
    pg_user: str = os.getenv("PGUSER", "postgres")
    pg_password: str = os.getenv("PGPASSWORD", "postgres")
    session_secret: str = os.getenv("SESSION_SECRET", "sst-protegerips-local-dev-secret-change-me")
    session_cookie_name: str = os.getenv("SESSION_COOKIE_NAME", "sst_session")
    session_max_age: int = int(os.getenv("SESSION_MAX_AGE", "28800"))
    cors_origins_raw: str = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins_raw.split(",") if origin.strip()]


settings = Settings()
