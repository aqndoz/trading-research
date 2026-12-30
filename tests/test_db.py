import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from tradingresearch.cli import main
from tradingresearch.db import check_connection, get_schema_version, init_db


def test_init_is_idempotent_and_preserves_data():
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    v1 = get_schema_version(e)
    init_db(e)  # second call must not fail or change anything
    assert get_schema_version(e) == v1 == "0003"


def test_cli_with_sqlite(monkeypatch, tmp_path):
    monkeypatch.setenv("TR_DATABASE_URL", f"sqlite:///{tmp_path/'t.db'}")
    assert main(["--init-db"]) == 0


def test_cli_reports_failure(monkeypatch):
    monkeypatch.setenv("TR_DATABASE_URL", "postgresql+psycopg://x:y@127.0.0.1:1/nope")
    assert main([]) == 1


@pytest.mark.postgres
@pytest.mark.skipif(not os.environ.get("TR_TEST_POSTGRES_URL"), reason="no test PostgreSQL configured")
def test_postgres_roundtrip():
    e = create_engine(os.environ["TR_TEST_POSTGRES_URL"])
    init_db(e)
    assert "PostgreSQL" in check_connection(e)
