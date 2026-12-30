"""US Federal Reserve press releases from the official RSS feed: headline and link only.

The feed holds only recent items, so history builds up from the first run.
Same rule as filings: known from midnight New York time after the release day.
"""
from __future__ import annotations

import logging
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import load_settings
from .db import init_db, make_engine
from .schema import CollectionFailure, Document
from .sec import available_at

log = logging.getLogger(__name__)
SOURCE = "federal_reserve"
SYMBOL = "US-FED"
FEED = "https://www.federalreserve.gov/feeds/press_all.xml"


def download() -> bytes:
    req = urllib.request.Request(FEED, headers={"User-Agent": "trading-research (educational)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def ingest(engine: Engine, raw_dir: Path, *, fetch=download, now: datetime | None = None,
           source: str = SOURCE, symbol: str = SYMBOL, kind: str = "FED",
           zone: str = "America/New_York") -> int | None:
    """Store new items from a central bank's RSS feed."""
    now = now or datetime.now(timezone.utc)
    try:
        body = fetch()
        items = ET.fromstring(body).findall("./channel/item")
        if not items:
            raise ValueError("feed has no items")
        folder = raw_dir / source
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{now.strftime('%Y%m%dT%H%M%S%fZ')}.xml"
        new = []
        with Session(engine) as s:
            held = set(s.scalars(select(Document.external_id).where(Document.source == source)))
            for item in items:
                link = (item.findtext("link") or "").strip()
                title = (item.findtext("title") or "").strip()
                stamp = (item.findtext("pubDate") or "").strip()
                if not (link and title and stamp):
                    raise ValueError("item is missing its link, title or date")
                # RBNZ reuses headlines across years, so prefer the feed's own id
                key = ((item.findtext("guid") or "").strip() if source != SOURCE else "")
                key = (key or link.rsplit("/", 1)[-1])[-128:]
                if key in held:
                    continue
                held.add(key)
                day = parsedate_to_datetime(stamp).astimezone(ZoneInfo(zone)).date()
                new.append(Document(
                    source=source, external_id=key, symbol=symbol, kind=kind,
                    event_codes=(item.findtext("category") or "").strip()[:128],
                    title=title, url=link, published_on=day, source_timestamp=stamp[:40],
                    available_at=available_at(day, zone), retrieved_at=now,
                    reliability="official_central_bank", raw_path=str(path)))
            if new:
                with open(path, "xb") as f:
                    f.write(body)
                s.add_all(new)
                s.commit()
        return len(new)
    except Exception as e:
        log.error("collection failed: %s", e)
        with Session(engine) as s:
            s.add(CollectionFailure(symbol=symbol, source=source, error=f"{type(e).__name__}: {e}"))
            s.commit()
        return None


def main() -> int:
    s = load_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s: %(message)s")
    engine = make_engine(s)
    init_db(engine)
    added = ingest(engine, s.data_dir / "raw")
    log.info("US-FED %s", "failed" if added is None else f"ok added={added}")
    return 1 if added is None else 0


if __name__ == "__main__":
    sys.exit(main())
