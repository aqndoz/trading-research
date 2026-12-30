import json
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from tradingresearch.db import init_db
from tradingresearch.sec import documents_as_of, ingest, ingest_company


def page(*filings):
    keys = ["accessionNumber", "form", "filingDate", "items", "primaryDocDescription",
            "primaryDocument", "acceptanceDateTime"]
    return {k: [f[i] for f in filings] for i, k in enumerate(keys)}


RECENT = page(("0-1", "8-K", "2024-01-30", "2.02,9.01", "8-K", "a.htm", "2024-01-30T16:30:00.000Z"),
              ("0-2", "4", "2024-01-30", "", "", "b.htm", ""))
OLDER = page(("0-3", "10-K", "2016-03-01", "", "10-K", "c.htm", ""))


def fetch(url):
    if url.endswith("-001.json"):
        return json.dumps(OLDER).encode()
    return json.dumps({"filings": {"recent": RECENT, "files": [
        {"name": "CIK0000000001-submissions-001.json", "filingTo": "2016-12-31"}]}}).encode()


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


@pytest.fixture
def engine(tmp_path):
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    assert ingest(e, "TEST", 1, tmp_path, fetch) == 2  # form 4 ignored, older page read
    return e


def test_hidden_until_day_after_filing(engine):
    assert [d.external_id for d in documents_as_of(engine, utc(2024, 1, 31, 4, 59))] == ["0-3"]
    later = documents_as_of(engine, utc(2024, 1, 31, 5, 0))
    assert [d.external_id for d in later] == ["0-3", "0-1"]
    assert later[1].event_codes == "2.02,9.01"


def test_second_run_adds_nothing(engine, tmp_path):
    assert ingest(engine, "TEST", 1, tmp_path, fetch) == 0


def test_failure_logged(engine, tmp_path):
    def broken(url):
        raise ConnectionError("down")
    assert ingest(engine, "TEST", 1, tmp_path, broken) is None


def test_former_company_number_read_without_duplicates(tmp_path):
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    asked = []

    def record(url):
        asked.append(url)
        return fetch(url)

    inst = {"symbol": "TEST", "former_ciks": [2]}
    assert ingest_company(e, inst, {"TEST": 1}, tmp_path, record, date(2015, 1, 1)) == 2
    assert any("CIK0000000002.json" in u for u in asked)
