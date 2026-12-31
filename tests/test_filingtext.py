from datetime import date, datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from tradingresearch.db import init_db
from tradingresearch.filingtext import collect, texts_as_of
from tradingresearch.schema import Document
from tradingresearch.sec import available_at

SUBMISSION = b"""<SEC-DOCUMENT>
<DOCUMENT>
<TYPE>8-K
<FILENAME>a.htm
<TEXT>
<html><ix:header>hidden</ix:header><p>Item 2.02&#160;Results</p></html>
</TEXT>
</DOCUMENT>
<DOCUMENT>
<TYPE>EX-99.1
<FILENAME>b.htm
<TEXT>
<div>Revenue rose.</div><table><tr><td>Sales</td><td>10</td></tr></table>
</TEXT>
</DOCUMENT>
<DOCUMENT>
<TYPE>GRAPHIC
<FILENAME>c.jpg
<TEXT>
begin 644 c.jpg
</TEXT>
</DOCUMENT>
"""


def setup():
    e = create_engine("sqlite://", poolclass=StaticPool)
    init_db(e)
    day = date(2024, 1, 30)
    with Session(e) as s:
        s.add(Document(source="sec_edgar", external_id="0-1", symbol="T", kind="8-K",
                       event_codes="2.02", title="8-K", url="https://x.test/d/1/01/a.htm",
                       published_on=day, source_timestamp="", available_at=available_at(day),
                       retrieved_at=datetime.now(timezone.utc), reliability="official_filing",
                       raw_path="p"))
        s.commit()
    return e


def test_text_stored_once_and_hidden_until_filing_is_public(tmp_path):
    e, asked = setup(), []

    def fetch(url):
        asked.append(url)
        return SUBMISSION

    assert collect(e, tmp_path, fetch) == (1, 0, 0)
    assert collect(e, tmp_path, fetch) == (0, 0, 0)
    assert asked == ["https://x.test/d/1/01/0-1.txt"]
    assert texts_as_of(e, datetime(2024, 1, 31, 4, tzinfo=timezone.utc)) == []
    rows = texts_as_of(e, datetime(2024, 1, 31, 5, tzinfo=timezone.utc))
    assert [(section, text) for _, section, text in rows] == [
        ("8-K", "Item 2.02 Results"), ("EX-99.1", "Revenue rose.\nSales 10")]


def test_unreadable_filing_is_logged_and_retried_later(tmp_path):
    e = setup()
    assert collect(e, tmp_path, lambda url: b"nothing") == (0, 1, 1)
