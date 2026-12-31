"""All tables. Price rows are append-only and belong to a dataset (one retrieval)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (Date, DateTime, Double, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class SchemaInfo(Base):
    __tablename__ = "schema_info"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(256))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Instrument(Base):
    __tablename__ = "instruments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    asset_type: Mapped[str] = mapped_column(String(16))  # equity | index | fx
    currency: Mapped[str] = mapped_column(String(8), default="")


class Dataset(Base):
    """One retrieval of one instrument. This is the 'data version' unit."""
    __tablename__ = "datasets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    source: Mapped[str] = mapped_column(String(64))
    frequency: Mapped[str] = mapped_column(String(8))          # '1d'
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    first_obs: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_obs: Mapped[date | None] = mapped_column(Date, nullable=True)
    row_count: Mapped[int] = mapped_column(Integer)
    content_sha256: Mapped[str] = mapped_column(String(64))
    raw_path: Mapped[str] = mapped_column(String(512))
    limitations: Mapped[str] = mapped_column(Text, default="")


class PriceBar(Base):
    __tablename__ = "price_bars"
    __table_args__ = (UniqueConstraint("dataset_id", "bar_date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    bar_date: Mapped[date] = mapped_column(Date)   # observation date (as provided by source)
    open: Mapped[float | None] = mapped_column(Double, nullable=True)
    high: Mapped[float | None] = mapped_column(Double, nullable=True)
    low: Mapped[float | None] = mapped_column(Double, nullable=True)
    close: Mapped[float | None] = mapped_column(Double, nullable=True)
    adj_close: Mapped[float | None] = mapped_column(Double, nullable=True)
    volume: Mapped[float | None] = mapped_column(Double, nullable=True)


class CorporateAction(Base):
    __tablename__ = "corporate_actions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    action_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(16))   # dividend | split
    value: Mapped[float] = mapped_column(Double)    # cash per share, or split ratio


class ValidationIssue(Base):
    """Flags only. Data is never silently corrected."""
    __tablename__ = "validation_issues"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), index=True)
    bar_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    check: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str] = mapped_column(Text)


class CollectionFailure(Base):
    __tablename__ = "collection_failures"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    symbol: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(64))
    error: Mapped[str] = mapped_column(Text)


class EconomicDataset(Base):
    """One download of one economic series (all its published vintages)."""
    __tablename__ = "economic_datasets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    series: Mapped[str] = mapped_column(String(32), index=True)
    source: Mapped[str] = mapped_column(String(64))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    content_sha256: Mapped[str] = mapped_column(String(64))
    raw_path: Mapped[str] = mapped_column(String(512))
    limitations: Mapped[str] = mapped_column(Text, default="")


class EconomicValue(Base):
    """A row exists only when a vintage CHANGED a period's value. NULL = withdrawn."""
    __tablename__ = "economic_values"
    __table_args__ = (UniqueConstraint("dataset_id", "period", "vintage"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("economic_datasets.id"), index=True)
    period: Mapped[date] = mapped_column(Date)
    vintage: Mapped[str] = mapped_column(String(32))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    value: Mapped[float | None] = mapped_column(Double, nullable=True)


class Document(Base):
    """One published item (metadata and link only). Append-only."""
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("source", "symbol", "external_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(128))
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(16))        # e.g. 8-K, 10-Q
    event_codes: Mapped[str] = mapped_column(String(128))  # 8-K item numbers, e.g. 2.02 = results
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    published_on: Mapped[date] = mapped_column(Date)
    source_timestamp: Mapped[str] = mapped_column(String(40))  # as received; NOT trusted
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reliability: Mapped[str] = mapped_column(String(32))
    raw_path: Mapped[str] = mapped_column(String(512))


class DocumentText(Base):
    """Text of one part of a filing. Visible whenever its Document is."""
    __tablename__ = "document_texts"
    __table_args__ = (UniqueConstraint("document_id", "position"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(32))  # 8-K, EX-99.1 (often the press release)
    text: Mapped[str] = mapped_column(Text)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    raw_path: Mapped[str] = mapped_column(String(512))
