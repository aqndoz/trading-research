from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from tradingresearch.db import init_db
from tradingresearch.fed import ingest
from tradingresearch.rbnz import FEED_ARGS
from tradingresearch.sec import documents_as_of

ITEM = ("<item><guid>{%s}</guid><title>OCR on hold</title>"
        "<link>https://example.test/%s/ocr-on-hold</link>"
        "<pubDate>Fri, 20 Feb 2026 00:00:00 +1300</pubDate></item>")
FEED = f"<rss><channel>{ITEM % ('A', '02')}{ITEM % ('B', '04')}</channel></rss>".encode()


def test_nz_release_day_and_repeated_headlines(tmp_path):
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    assert ingest(e, tmp_path, fetch=lambda: FEED, **FEED_ARGS) == 2
    # midnight after 20 Feb in Auckland is 11:00 UTC on 20 Feb
    assert documents_as_of(e, datetime(2026, 2, 20, 10, 59, tzinfo=timezone.utc)) == []
    assert len(documents_as_of(e, datetime(2026, 2, 20, 11, tzinfo=timezone.utc))) == 2
