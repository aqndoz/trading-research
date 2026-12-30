from datetime import date, datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from tradingresearch.db import init_db
from tradingresearch.economic import as_of
from tradingresearch.treasury import ingest

CSV = b'Date,"2 Yr","10 Yr"\n01/03/2024,4.33,3.91\n01/02/2024,4.33,\n'
NOW = datetime(2024, 6, 1, tzinfo=timezone.utc)


def test_yield_known_only_next_day_and_gaps_not_filled(tmp_path):
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    run = lambda: ingest(e, tmp_path, fetch=lambda y: CSV, first_year=2024, now=NOW)
    assert run()["UST10Y"].startswith("stored")
    assert run()["UST10Y"] == "unchanged"
    same_day = datetime(2024, 1, 3, 23, tzinfo=timezone.utc)
    next_day = datetime(2024, 1, 4, 5, tzinfo=timezone.utc)
    assert as_of(e, "UST10Y", same_day).empty
    assert as_of(e, "UST10Y", next_day).to_dict() == {date(2024, 1, 3): 3.91}
    assert len(as_of(e, "UST2Y", next_day)) == 2
