from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from tradingresearch.db import init_db
from tradingresearch.ingest import ingest_symbol, load_bars, save_raw
from tradingresearch.providers import FetchResult
from tradingresearch.schema import CollectionFailure, Dataset, PriceBar, ValidationIssue
from tradingresearch.validation import validate_bars

INST = {"symbol": "TEST", "name": "Test", "asset_type": "equity", "currency": "USD"}


def good_bars(n=10, start="2024-01-02"):
    idx = pd.bdate_range(start, periods=n)
    base = 100 + np.arange(n, dtype=float)
    return pd.DataFrame({"open": base, "high": base + 1, "low": base - 1, "close": base + 0.5,
                         "adj_close": base + 0.4, "volume": 1000.0}, index=idx)


class Fake:
    name = "fake"

    def __init__(self, bars=None, actions=None, fail=False):
        self.bars, self.fail = bars if bars is not None else good_bars(), fail
        self.actions = actions if actions is not None else pd.DataFrame(
            [(date(2024, 1, 4), "dividend", 0.25)], columns=["action_date", "kind", "value"])

    def fetch(self, symbol, start, end):
        if self.fail:
            raise ConnectionError("network down")
        return FetchResult("fake", self.bars, self.actions, "test limitation")


@pytest.fixture
def engine():
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    return e


NOW = datetime(2024, 6, 1, tzinfo=timezone.utc)


def run(engine, tmp_path, provider=None, now=NOW):
    return ingest_symbol(engine, provider or Fake(), INST, date(2024, 1, 1), None,
                         tmp_path, now=now)


# ---- migrations ----
def test_migration_creates_tables(engine):
    names = set(inspect(engine).get_table_names())
    assert {"instruments", "datasets", "price_bars", "corporate_actions",
            "validation_issues", "collection_failures", "schema_info"} <= names


def test_migration_adopts_phase1_database():
    e = create_engine("sqlite://", poolclass=StaticPool)
    with e.begin() as c:  # simulate a Phase 1 database
        c.execute(text("create table schema_info(key varchar primary key, value varchar, updated_at datetime)"))
        c.execute(text("insert into schema_info values('schema_version','0.1.0-foundation',null)"))
    init_db(e)
    with e.connect() as c:
        assert c.execute(text("select value from schema_info")).scalar() == "0.1.0-foundation"


# ---- validation ----
def checks(df, **kw):
    return {i.check for i in validate_bars(df, today=date(2024, 6, 1), **kw)}


def test_clean_data_has_no_issues():
    assert checks(good_bars()) == set()


def test_detects_duplicates_missing_gap_outlier_future_ohlc():
    df = good_bars(12)
    df = pd.concat([df, df.iloc[[3]]])                       # duplicate (also out of order)
    fut = df.iloc[[0]].copy(); fut.index = pd.DatetimeIndex(["2024-06-02"])
    df.iloc[2, df.columns.get_loc("close")] = np.nan          # missing
    df.iloc[5, df.columns.get_loc("adj_close")] = 1000.0      # outlier
    df.iloc[6, df.columns.get_loc("high")] = 0.5              # ohlc
    df.iloc[8, df.columns.get_loc("adj_close")] = -1          # non-positive
    df = pd.concat([df, fut])                                  # observation in the future
    got = checks(df)
    assert {"duplicate", "missing_value", "large_move", "ohlc_inconsistent",
            "non_positive", "future_date", "date_order"} <= got


def test_detects_gap():
    df = pd.concat([good_bars(3, "2024-01-02"), good_bars(3, "2024-02-01")])
    assert "gap" in checks(df)


def test_empty_flagged():
    assert checks(pd.DataFrame(columns=["close"])) == {"empty"}


# ---- ingestion ----
def test_ingest_stores_provenance(engine, tmp_path):
    r = run(engine, tmp_path)
    assert r.status == "stored" and r.rows == 10
    with Session(engine) as s:
        ds = s.get(Dataset, r.dataset_id)
        assert ds.source == "fake" and ds.frequency == "1d" and ds.limitations == "test limitation"
        assert ds.retrieved_at is not None and ds.first_obs == date(2024, 1, 2)
        assert len(s.scalars(select(PriceBar)).all()) == 10


def test_raw_file_never_overwritten(tmp_path):
    p, _ = save_raw(good_bars(), pd.DataFrame(), tmp_path, "fake", "TEST", NOW)
    with pytest.raises(FileExistsError):
        save_raw(good_bars(), pd.DataFrame(), tmp_path, "fake", "TEST", NOW)
    assert p.exists()


def test_same_content_not_duplicated_but_changes_create_new_version(engine, tmp_path):
    a = run(engine, tmp_path)
    b = run(engine, tmp_path, now=datetime(2024, 6, 2, tzinfo=timezone.utc))
    assert b.status == "unchanged" and b.dataset_id == a.dataset_id
    revised = good_bars()
    revised.iloc[0, revised.columns.get_loc("adj_close")] = 99.0   # source revised history
    c = run(engine, tmp_path, Fake(revised), now=datetime(2024, 6, 3, tzinfo=timezone.utc))
    assert c.status == "stored" and c.dataset_id != a.dataset_id
    # the original version is untouched
    old = load_bars(engine, "TEST", dataset_id=a.dataset_id)
    assert old["adj_close"].iloc[0] == pytest.approx(100.4)


def test_failure_is_logged_not_raised(engine, tmp_path):
    r = run(engine, tmp_path, Fake(fail=True))
    assert r.status == "failed"
    with Session(engine) as s:
        f = s.scalars(select(CollectionFailure)).one()
        assert "network down" in f.error


def test_issues_stored_and_data_not_fabricated(engine, tmp_path):
    df = good_bars()
    df.iloc[3, df.columns.get_loc("close")] = np.nan
    r = run(engine, tmp_path, Fake(df))
    assert r.issues >= 1
    with Session(engine) as s:
        assert any(i.check == "missing_value" for i in s.scalars(select(ValidationIssue)))
        bar = s.scalars(select(PriceBar).where(PriceBar.bar_date == df.index[3].date())).one()
        assert bar.close is None          # left missing, not filled


def test_duplicate_dates_do_not_crash(engine, tmp_path):
    df = good_bars()
    r = run(engine, tmp_path, Fake(pd.concat([df, df.iloc[[1]]])))
    assert r.status == "stored" and r.rows == 10 and r.issues >= 1


# ---- point-in-time ----
def test_as_of_returns_version_known_then_and_hides_future_dates(engine, tmp_path):
    run(engine, tmp_path, Fake(good_bars(5)), now=datetime(2024, 3, 1, tzinfo=timezone.utc))
    run(engine, tmp_path, Fake(good_bars(10)), now=datetime(2024, 6, 1, tzinfo=timezone.utc))
    early = load_bars(engine, "TEST", as_of=datetime(2024, 4, 1, tzinfo=timezone.utc))
    late = load_bars(engine, "TEST", as_of=datetime(2024, 7, 1, tzinfo=timezone.utc))
    assert len(early) == 5 and len(late) == 10
    assert len(load_bars(engine, "TEST", as_of=datetime(2024, 2, 1, tzinfo=timezone.utc))) == 0
    cut = load_bars(engine, "TEST", as_of=datetime(2024, 7, 1, tzinfo=timezone.utc).replace(month=6, day=1))
    assert pd.to_datetime(cut.index).max().date() <= date(2024, 6, 1)


def test_yahoo_provider_normalises_yfinance_frame(monkeypatch):
    import sys, types
    idx = pd.DatetimeIndex(["2024-01-02", "2024-01-03"], tz="America/New_York")
    raw = pd.DataFrame({"Open": [1.0, 2], "High": [2.0, 3], "Low": [0.5, 1], "Close": [1.5, 2.5],
                        "Adj Close": [1.4, 2.4], "Volume": [10, 20],
                        "Dividends": [0.0, 0.3], "Stock Splits": [0.0, 2.0]}, index=idx)
    fake = types.SimpleNamespace(Ticker=lambda s: types.SimpleNamespace(history=lambda **k: raw))
    monkeypatch.setitem(sys.modules, "yfinance", fake)
    from tradingresearch.providers.yahoo import YahooProvider
    r = YahooProvider().fetch("X", date(2024, 1, 1), None)
    assert list(r.bars.columns) == ["open", "high", "low", "close", "adj_close", "volume"]
    assert r.bars.index.tz is None and r.bars.index[0] == pd.Timestamp("2024-01-02")
    assert sorted(r.actions["kind"]) == ["dividend", "split"]
    assert "unofficial" in r.limitations.lower()


def test_downgrade_then_upgrade(engine):
    from alembic import command
    from alembic.config import Config
    from tradingresearch.db import MIGRATIONS
    cfg = Config(); cfg.set_main_option("script_location", str(MIGRATIONS))
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.downgrade(cfg, "base")
        assert "price_bars" not in inspect(c).get_table_names()
        command.upgrade(cfg, "head")
        assert "price_bars" in inspect(c).get_table_names()


def utc(month, day, hour=0):
    return datetime(2024, month, day, hour, tzinfo=timezone.utc)


def test_reverted_revision_is_recorded(engine, tmp_path):
    changed = good_bars()
    changed.iloc[0, changed.columns.get_loc("adj_close")] = 99.0
    for day, bars in [(1, good_bars()), (2, changed), (3, good_bars())]:
        assert run(engine, tmp_path, Fake(bars), now=utc(6, day)).status == "stored"
    assert load_bars(engine, "TEST")["adj_close"].iloc[0] == pytest.approx(100.4)


def test_same_day_bar_hidden_in_any_time_zone(engine, tmp_path):
    run(engine, tmp_path)
    auckland_morning = datetime(2024, 1, 3, 9, tzinfo=ZoneInfo("Pacific/Auckland"))
    for when in (auckland_morning, utc(1, 3, 23)):
        assert all(d < date(2024, 1, 3) for d in load_bars(engine, "TEST", as_of=when).index)


def test_as_of_without_time_zone_rejected(engine):
    with pytest.raises(ValueError):
        load_bars(engine, "TEST", as_of=datetime(2024, 1, 3))


def test_unfinished_bar_hidden_until_confirmed(engine, tmp_path):
    bars = good_bars(3)  # 2, 3 and 4 January
    first = run(engine, tmp_path, Fake(bars), now=utc(1, 4, 16))
    assert first.issues == 1
    assert load_bars(engine, "TEST").index.max() == date(2024, 1, 3)
    assert run(engine, tmp_path, Fake(bars), now=utc(1, 4, 20)).status == "unchanged"
    assert run(engine, tmp_path, Fake(bars), now=utc(1, 5)).status == "stored"
    assert load_bars(engine, "TEST").index.max() == date(2024, 1, 4)
    assert run(engine, tmp_path, Fake(bars), now=utc(1, 6)).status == "unchanged"
