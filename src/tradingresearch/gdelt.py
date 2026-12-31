"""World news headlines and links from GDELT (source: The GDELT Project, gdeltproject.org).

Metadata only, never article text. GDELT's time is when it FIRST SAW an article, not when it was
published. An item counts as known from midnight UTC after that day. Headlines are unverified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import load_settings
from .db import init_db, make_engine
from .schema import CollectionFailure, Document
from .sec import available_at

log = logging.getLogger(__name__)
SOURCE = "gdelt"
API = "https://api.gdeltproject.org/api/v2/doc/doc"
CAP = 250       # most GDELT returns per request
PAUSE = 10      # seconds between requests (GDELT asks for at least 5)
GIVE_UP = 3     # stop after this many failures in a row


def download(query: str, start: datetime, end: datetime) -> bytes:
    url = API + "?" + urllib.parse.urlencode({
        "query": f"{query} sourcelang:english", "mode": "artlist", "format": "json",
        "maxrecords": CAP, "sort": "datedesc",
        "startdatetime": start.strftime("%Y%m%d%H%M%S"),
        "enddatetime": end.strftime("%Y%m%d%H%M%S")})
    req = urllib.request.Request(url, headers={"User-Agent": "trading-research (educational)"})
    for wait in (60, None):
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None:
                raise
            time.sleep(wait)  # asked to slow down: wait, try once more


def ingest(engine: Engine, topic: str, query: str, start: datetime, raw_dir: Path,
           *, fetch=download, now: datetime | None = None) -> int | None:
    """Collect one UTC day. Returns items added, or None on failure."""
    now = now or datetime.now(timezone.utc)
    try:
        body = fetch(query, start, start + timedelta(days=1, seconds=-1))
        try:
            articles = json.loads(body, strict=False).get("articles", [])
        except ValueError:  # GDELT reports some errors as plain text
            raise ValueError(f"GDELT said: {body[:200]!r}") from None
        if len(articles) >= CAP:
            log.warning("%s %s: hit the %d item limit, some were missed", topic, start.date(), CAP)
        folder = raw_dir / SOURCE / topic
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{now.strftime('%Y%m%dT%H%M%S%fZ')}_{start:%Y%m%d}.json"
        new = []
        with Session(engine) as s:
            held = set(s.scalars(select(Document.external_id).where(
                Document.source == SOURCE, Document.symbol == topic)))
            for a in articles:
                url, seen = a.get("url", ""), a.get("seendate", "")
                key = hashlib.sha256(url.encode()).hexdigest()
                if not (url and seen and a.get("title")) or key in held:
                    continue
                held.add(key)
                day = datetime.strptime(seen, "%Y%m%dT%H%M%SZ").date()
                new.append(Document(
                    source=SOURCE, external_id=key, symbol=topic, kind="NEWS", event_codes="",
                    title=a["title"], url=url, published_on=day, source_timestamp=seen,
                    available_at=available_at(day, "UTC"), retrieved_at=now,
                    reliability="unverified_news", raw_path=str(path)))
            if new:
                with open(path, "xb") as f:
                    f.write(body)
                s.add_all(new)
                s.commit()
        return len(new)
    except Exception as e:
        log.error("collection failed for %s %s: %s", topic, start.date(), e)
        with Session(engine) as s:
            s.add(CollectionFailure(symbol=topic, source=SOURCE, error=f"{type(e).__name__}: {e}"))
            s.commit()
        return None


def collect(engine: Engine, topics: dict[str, str], days: int, raw_dir: Path, *,
            fetch=download, now: datetime | None = None) -> tuple[int, int]:
    """The last `days` complete UTC days, newest first. Returns (added, failures)."""
    now = now or datetime.now(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    added = failed = in_a_row = 0
    for back in range(1, days + 1):
        for topic, query in topics.items():
            n = ingest(engine, topic, query, midnight - timedelta(days=back), raw_dir,
                       fetch=fetch, now=now)
            if n is None:
                failed, in_a_row = failed + 1, in_a_row + 1
                if in_a_row >= GIVE_UP:
                    log.error("GDELT keeps refusing; stopping until the next run")
                    return added, failed
            else:
                added, in_a_row = added + n, 0
                log.info("%-11s %s added=%d", topic, (midnight - timedelta(days=back)).date(), n)
    return added, failed


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Collect world news headlines")
    p.add_argument("--config", default="config/news.toml")
    p.add_argument("--days", type=int, default=3, choices=range(1, 8))
    a = p.parse_args(argv)
    s = load_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s: %(message)s")
    with open(a.config, "rb") as f:
        topics = tomllib.load(f)["topics"]
    engine = make_engine(s)
    init_db(engine)
    added, failed = collect(engine, topics, a.days, s.data_dir / "raw")
    log.info("NEWS added=%d failed_requests=%d", added, failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
