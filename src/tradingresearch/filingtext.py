"""Download the text of 8-K announcements (and their EX-99 exhibits) already listed by tr-filings.

Resumable: filings that already have text are skipped. A filing's text becomes visible at the
same time as the filing itself.
"""
from __future__ import annotations

import argparse
import gzip
import logging
import os
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import load_settings
from .db import init_db, make_engine
from .schema import CollectionFailure, Document, DocumentText
from .sec import SOURCE, make_fetch

log = logging.getLogger(__name__)
GIVE_UP = 5  # stop after this many failures in a row
BLOCKS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        # ix:header holds hidden machine-readable tags, not words anyone read
        if tag in ("script", "style", "ix:header"):
            self.skip += 1
        elif tag in BLOCKS:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "ix:header"):
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def to_text(body: str) -> str:
    p = _Text()
    p.feed(body)
    p.close()
    lines = (" ".join(line.split()) for line in "".join(p.parts).split("\n"))
    return "\n".join(line for line in lines if line).replace("\x00", "")


def sections(submission: str) -> list[tuple[str, str]]:
    """(type, text) for the 8-K itself and each EX-99 exhibit. Images and data files are skipped."""
    out = []
    for doc in re.findall(r"<DOCUMENT>(.*?)</DOCUMENT>", submission, re.S):
        kind = re.search(r"<TYPE>([^\r\n<]+)", doc)
        name = re.search(r"<FILENAME>([^\r\n<]+)", doc)
        body = re.search(r"<TEXT>(.*)</TEXT>", doc, re.S)
        if not (kind and body):
            continue
        kind = kind[1].strip().upper()
        if not kind.startswith(("8-K", "EX-99")):
            continue
        if name and not name[1].strip().lower().endswith((".htm", ".html", ".txt")):
            continue  # e.g. a PDF copy
        text = to_text(body[1])
        if text:
            out.append((kind[:32], text))
    return out


def full_url(doc: Document) -> str:
    folder = doc.url.rsplit("/", 1)[0]
    return f"{folder}/{doc.external_id}.txt"


def pending(session: Session) -> list[Document]:
    done = select(DocumentText.document_id)
    return list(session.scalars(select(Document).where(
        Document.source == SOURCE, Document.kind.in_(["8-K", "8-K/A"]),
        Document.id.not_in(done)).order_by(Document.published_on.desc(), Document.id)))


def collect(engine: Engine, raw_dir: Path, fetch, *, limit: int | None = None,
            now: datetime | None = None) -> tuple[int, int, int]:
    """Returns (done, failed, still remaining)."""
    now = now or datetime.now(timezone.utc)
    done = failed = in_a_row = 0
    with Session(engine, expire_on_commit=False) as s:
        todo = pending(s)
        for doc in todo[:limit]:
            try:
                body = fetch(full_url(doc))
                parts = sections(body.decode("utf-8", errors="replace"))
                if not parts:
                    raise ValueError("no readable 8-K text in the filing")
                folder = raw_dir / SOURCE / doc.symbol / "text"
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"{doc.external_id}_{now:%Y%m%dT%H%M%S%fZ}.txt.gz"
                with open(path, "xb") as f:
                    f.write(gzip.compress(body))
                s.add_all(DocumentText(document_id=doc.id, position=i, section=kind, text=text,
                                       retrieved_at=now, raw_path=str(path))
                          for i, (kind, text) in enumerate(parts))
                s.commit()
                done, in_a_row = done + 1, 0
                if done % 100 == 0:
                    log.info("%d of %d done", done, len(todo))
            except Exception as e:
                s.rollback()
                log.error("failed %s %s: %s", doc.symbol, doc.external_id, e)
                s.add(CollectionFailure(symbol=doc.symbol, source=SOURCE,
                                        error=f"{doc.external_id}: {type(e).__name__}: {e}"))
                s.commit()
                failed, in_a_row = failed + 1, in_a_row + 1
                if in_a_row >= GIVE_UP:
                    log.error("too many failures in a row; stopping")
                    break
        remaining = len(pending(s))
    return done, failed, remaining


def texts_as_of(engine: Engine, when: datetime, symbol: str | None = None):
    """(Document, section, text) rows a model could have read at `when`."""
    if when.tzinfo is None:
        raise ValueError("as_of needs a time zone")
    q = (select(Document, DocumentText.section, DocumentText.text)
         .join(DocumentText, DocumentText.document_id == Document.id)
         .where(Document.available_at <= when.astimezone(timezone.utc)))
    if symbol:
        q = q.where(Document.symbol == symbol)
    with Session(engine) as s:
        return [tuple(r) for r in s.execute(
            q.order_by(Document.available_at, Document.id, DocumentText.position))]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Download the text of 8-K announcements")
    p.add_argument("--limit", type=int)
    a = p.parse_args(argv)
    s = load_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s: %(message)s")
    email = os.environ.get("TR_SEC_CONTACT_EMAIL", "").strip()
    if "@" not in email:
        log.error("Add TR_SEC_CONTACT_EMAIL=your@email to the .env file")
        return 1
    engine = make_engine(s)
    init_db(engine)
    done, failed, remaining = collect(engine, s.data_dir / "raw", make_fetch(email),
                                      limit=a.limit)
    log.info("FILING TEXT done=%d failed=%d remaining=%d", done, failed, remaining)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
