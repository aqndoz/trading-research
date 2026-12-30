"""Reserve Bank of New Zealand news releases (includes OCR decisions): headline and link only.

RBNZ terms allow automated access at up to 120 requests an hour with the User-Agent below.
This makes one request per run. Known from midnight New Zealand time after the release day.
"""
from __future__ import annotations

import logging
import sys
import urllib.request

from .config import load_settings
from .db import init_db, make_engine
from .fed import ingest

log = logging.getLogger(__name__)
FEED = "https://www.rbnz.govt.nz/feeds/news"
AGENT = "RBNZ-Automated-Agent/PersonalResearch/tradingresearch"
FEED_ARGS = dict(source="rbnz", symbol="NZ-RBNZ", kind="RBNZ", zone="Pacific/Auckland")


def download() -> bytes:
    req = urllib.request.Request(FEED, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def main() -> int:
    s = load_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s: %(message)s")
    engine = make_engine(s)
    init_db(engine)
    added = ingest(engine, s.data_dir / "raw", fetch=download, **FEED_ARGS)
    log.info("NZ-RBNZ %s", "failed" if added is None else f"ok added={added}")
    return 1 if added is None else 0


if __name__ == "__main__":
    sys.exit(main())
