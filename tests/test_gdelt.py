import json
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from tradingresearch.db import init_db
from tradingresearch.gdelt import collect
from tradingresearch.sec import documents_as_of

NOW = datetime(2024, 3, 5, 12, tzinfo=timezone.utc)
BODY = json.dumps({"articles": [{"url": "https://example.test/a", "title": "A",
                                 "seendate": "20240304T101500Z"}]}).encode()


def engine():
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    return e


def test_news_hidden_until_next_day_and_not_duplicated(tmp_path):
    e = engine()
    fetch = lambda q, start, end: BODY
    assert collect(e, {"T": "x"}, 2, tmp_path, fetch=fetch, now=NOW) == (1, 0)
    assert documents_as_of(e, datetime(2024, 3, 4, 23, tzinfo=timezone.utc)) == []
    assert len(documents_as_of(e, datetime(2024, 3, 5, tzinfo=timezone.utc))) == 1


def test_gives_up_when_refused(tmp_path):
    asked = []

    def refuse(query, start, end):
        asked.append(query)
        return b"Please limit requests to one every 5 seconds"

    topics = {str(i): "x" for i in range(10)}
    assert collect(engine(), topics, 3, tmp_path, fetch=refuse, now=NOW) == (0, 3)
    assert len(asked) == 3
