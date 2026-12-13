"""Configuration from environment variables (optionally a .env file). No secrets in code."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL


@dataclass(frozen=True)
class Settings:
    env: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    database_url_override: str | None
    data_dir: Path
    log_level: str

    @property
    def database_url(self) -> str | URL:
        if self.database_url_override:
            return self.database_url_override
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


def load_settings(env_file: str | os.PathLike | None = None) -> Settings:
    load_dotenv(env_file)  # existing real env vars take precedence over .env
    g = os.environ.get
    return Settings(
        env=g("TR_ENV", "dev"),
        db_host=g("TR_DB_HOST", "localhost"),
        db_port=int(g("TR_DB_PORT", "5432")),
        db_name=g("TR_DB_NAME", "trading_research"),
        db_user=g("TR_DB_USER", "trading"),
        db_password=g("TR_DB_PASSWORD", ""),
        database_url_override=g("TR_DATABASE_URL") or None,
        data_dir=Path(g("TR_DATA_DIR", "data")),
        log_level=g("TR_LOG_LEVEL", "INFO"),
    )
