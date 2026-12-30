from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from tradingresearch.db import init_db
from tradingresearch.fed import ingest
from tradingresearch.sec import documents_as_of

FEED = (b"\xef\xbb\xbf<rss><channel><item><title>FOMC statement</title>"
        b"<link>https://example.test/monetary20240131a.htm</link>"
        b"<category>Monetary Policy</category>"
        b"<pubDate>Wed, 31 Jan 2024 19:00:00 GMT</pubDate></item></channel></rss>")


def test_release_hidden_until_next_day_and_not_duplicated(tmp_path):
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    assert ingest(e, tmp_path, fetch=lambda: FEED) == 1
    assert ingest(e, tmp_path, fetch=lambda: FEED) == 0
    assert documents_as_of(e, datetime(2024, 1, 31, 23, tzinfo=timezone.utc)) == []
    assert len(documents_as_of(e, datetime(2024, 2, 1, 5, tzinfo=timezone.utc))) == 1
    assert ingest(e, tmp_path, fetch=lambda: b"<html/>") is None
