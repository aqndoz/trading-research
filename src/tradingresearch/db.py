"""Database access. Phase 1 only provides connection + a tiny metadata table."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, String, create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

from .config import Settings


class Base(DeclarativeBase):
    pass


class SchemaInfo(Base):
    """Records which schema version / foundation init has been applied."""
    __tablename__ = "schema_info"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(256))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


def make_engine(settings: Settings) -> Engine:
    return create_engine(settings.database_url, pool_pre_ping=True)


def init_db(engine: Engine) -> None:
    """Idempotent: creates tables if missing, never drops or overwrites data."""
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        if s.get(SchemaInfo, "schema_version") is None:
            s.add(SchemaInfo(key="schema_version", value="0.1.0-foundation"))
            s.commit()


def check_connection(engine: Engine) -> str:
    with engine.connect() as c:
        return c.execute(text("select version()" if engine.dialect.name == "postgresql"
                              else "select sqlite_version()")).scalar_one()


def get_schema_version(engine: Engine) -> str | None:
    with Session(engine) as s:
        row = s.execute(select(SchemaInfo).where(SchemaInfo.key == "schema_version")).scalar_one_or_none()
        return row.value if row else None
