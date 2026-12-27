"""Database access. Schema is managed by Alembic (see migrations/)."""
from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import Settings
from .schema import Base, SchemaInfo  # noqa: F401  (re-exported)

MIGRATIONS = Path(__file__).parent / "migrations"


def make_engine(settings: Settings) -> Engine:
    return create_engine(settings.database_url, pool_pre_ping=True)


def init_db(engine: Engine) -> None:
    """Idempotent: applies pending migrations. Never drops data."""
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")


def check_connection(engine: Engine) -> str:
    q = "select version()" if engine.dialect.name == "postgresql" else "select sqlite_version()"
    with engine.connect() as c:
        return c.execute(text(q)).scalar_one()


def get_schema_version(engine: Engine) -> str | None:
    with engine.connect() as c:
        return MigrationContext.configure(c).get_current_revision()
