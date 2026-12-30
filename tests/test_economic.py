import io
from datetime import date, datetime, timezone

import openpyxl
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from tradingresearch.db import init_db
from tradingresearch.economic import as_of, ingest, parse
from tradingresearch.schema import CollectionFailure


def sheet(rows):
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    buf = io.BytesIO()
    book.save(buf)
    return buf.getvalue()


DATA = sheet([["DATE", "EMPLOY23M12", "EMPLOY24M1", "EMPLOY24M2"],
              ["2023:11", 100, 101, 101],
              ["2023:12", "#N/A", 110, "#N/A"]])


def utc(month, day):
    return datetime(2024, month, day, tzinfo=timezone.utc)


@pytest.fixture
def engine(tmp_path):
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    assert ingest(e, "EMPLOY", tmp_path, fetch=lambda s: DATA) == "stored"
    return e


def test_revisions_invisible_until_published(engine):
    nov, dec = date(2023, 11, 1), date(2023, 12, 1)
    assert as_of(engine, "EMPLOY", datetime(2023, 12, 31, tzinfo=timezone.utc)).empty
    assert as_of(engine, "EMPLOY", utc(1, 15)).to_dict() == {nov: 100}
    assert as_of(engine, "EMPLOY", utc(2, 15)).to_dict() == {nov: 101, dec: 110}
    assert as_of(engine, "EMPLOY", utc(3, 15)).to_dict() == {nov: 101}  # withdrawn


def test_only_changes_stored():
    assert len(parse(DATA, "EMPLOY", 2024)) == 4


def test_quarterly_vintage_is_late():
    row = parse(sheet([["DATE", "RUC65Q4"], ["1965:09", 4.4]]), "RUC", 2024)[0]
    assert row["available_at"] == datetime(1965, 12, 1, tzinfo=timezone.utc)


def test_same_file_unchanged(engine, tmp_path):
    assert ingest(engine, "EMPLOY", tmp_path, fetch=lambda s: DATA) == "unchanged"


def test_bad_file_logged_not_guessed(engine, tmp_path):
    bad = sheet([["DATE", "EMPLOY24M1"], ["2023:11", "oops"]])
    assert ingest(engine, "EMPLOY", tmp_path, fetch=lambda s: bad) == "failed"
    with Session(engine) as s:
        assert "oops" in s.scalars(select(CollectionFailure)).one().error
    assert not as_of(engine, "EMPLOY", utc(2, 15)).empty
