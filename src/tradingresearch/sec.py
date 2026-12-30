"""Company filings (8-K, 10-K, 10-Q) from SEC EDGAR: metadata and links only.

The API's acceptanceDateTime is unreliable (hours off, both directions), so it is stored but
never used. A filing counts as known from midnight New York time AFTER its filing date.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import tomllib
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import load_settings
from .db import init_db, make_engine
from .schema import CollectionFailure, Document

log = logging.getLogger(__name__)
SOURCE = "sec_edgar"
FORMS = {"8-K", "8-K/A", "10-K", "10-K/A", "10-Q", "10-Q/A"}
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS = "https://data.sec.gov/submissions/"


def available_at(filed: date, zone: str = "America/New_York") -> datetime:
    next_day = datetime.combine(filed + timedelta(days=1), datetime.min.time(),
                                ZoneInfo(zone))
    return next_day.astimezone(timezone.utc)


def make_fetch(email: str):
    def fetch(url: str) -> bytes:
        time.sleep(0.2)  # SEC allows 10 requests a second; stay well below
        req = urllib.request.Request(url, headers={"User-Agent": f"trading-research {email}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    return fetch


def ingest(engine: Engine, symbol: str, cik: int, raw_dir: Path, fetch, *,
           since: date = date(2015, 1, 1), now: datetime | None = None) -> int | None:
    """Store filings not already held. Returns how many were added, or None on failure."""
    now = now or datetime.now(timezone.utc)
    try:
        main = fetch(f"{SUBMISSIONS}CIK{cik:010d}.json")
        filings = json.loads(main)["filings"]
        pages = [(main, filings["recent"])]
        for extra in filings.get("files", []):
            if date.fromisoformat(extra["filingTo"]) >= since:
                body = fetch(SUBMISSIONS + extra["name"])
                pages.append((body, json.loads(body)))
        folder = raw_dir / SOURCE / symbol
        folder.mkdir(parents=True, exist_ok=True)
        added = 0
        with Session(engine) as s:
            held = set(s.scalars(select(Document.external_id).where(
                Document.source == SOURCE, Document.symbol == symbol)))
            for n, (body, page) in enumerate(pages):
                path = folder / f"{now.strftime('%Y%m%dT%H%M%S%fZ')}_{cik}_{n}.json"
                new = []
                for i, accession in enumerate(page["accessionNumber"]):
                    form, filed = page["form"][i], date.fromisoformat(page["filingDate"][i])
                    if form not in FORMS or filed < since or accession in held:
                        continue
                    held.add(accession)
                    new.append(Document(
                        source=SOURCE, external_id=accession, symbol=symbol, kind=form,
                        event_codes=page["items"][i] or "",
                        title=page["primaryDocDescription"][i] or form,
                        url=(f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                             f"{accession.replace('-', '')}/{page['primaryDocument'][i]}"),
                        published_on=filed,
                        source_timestamp=page["acceptanceDateTime"][i] or "",
                        available_at=available_at(filed), retrieved_at=now,
                        reliability="official_filing", raw_path=str(path)))
                if new:
                    with open(path, "xb") as f:
                        f.write(body)
                    s.add_all(new)
                    added += len(new)
            s.commit()
        return added
    except Exception as e:
        log.error("collection failed for %s: %s", symbol, e)
        with Session(engine) as s:
            s.add(CollectionFailure(symbol=symbol, source=SOURCE, error=f"{type(e).__name__}: {e}"))
            s.commit()
        return None


def ingest_company(engine: Engine, inst: dict, ciks: dict, raw_dir: Path, fetch,
                   since: date) -> int | None:
    """Current company number plus any former ones. Shared filings are stored once."""
    symbol = inst["symbol"]
    if symbol not in ciks:
        log.error("%s is not in the SEC company list", symbol)
        return None
    total = 0
    for cik in [ciks[symbol], *inst.get("former_ciks", [])]:
        added = ingest(engine, symbol, cik, raw_dir, fetch, since=since)
        if added is None:
            return None
        total += added
    return total


def documents_as_of(engine: Engine, when: datetime, symbol: str | None = None) -> list[Document]:
    """Everything a model could have known at `when`, oldest first."""
    if when.tzinfo is None:
        raise ValueError("as_of needs a time zone")
    q = select(Document).where(Document.available_at <= when.astimezone(timezone.utc))
    if symbol:
        q = q.where(Document.symbol == symbol)
    with Session(engine) as s:
        return list(s.scalars(q.order_by(Document.available_at, Document.external_id)))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Collect SEC company filings")
    p.add_argument("--universe", default="config/universe.toml")
    p.add_argument("--since", default="2015-01-01")
    a = p.parse_args(argv)
    s = load_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s: %(message)s")
    email = os.environ.get("TR_SEC_CONTACT_EMAIL", "").strip()
    if "@" not in email:
        log.error("Add TR_SEC_CONTACT_EMAIL=your@email to the .env file (the SEC requires it)")
        return 1
    with open(a.universe, "rb") as f:
        companies = [i for i in tomllib.load(f)["instrument"] if i["asset_type"] == "equity"]
    engine = make_engine(s)
    init_db(engine)
    fetch = make_fetch(email)
    try:
        ciks = {r["ticker"]: r["cik_str"] for r in json.loads(fetch(TICKERS_URL)).values()}
    except Exception as e:
        log.error("could not get the company list: %s", e)
        return 1
    failed = 0
    for inst in companies:
        symbol = inst["symbol"]
        added = ingest_company(engine, inst, ciks, s.data_dir / "raw", fetch,
                               date.fromisoformat(a.since))
        docs = documents_as_of(engine, datetime.now(timezone.utc) + timedelta(days=2), symbol)
        log.info("%-5s %s added=%s total=%s earliest=%s", symbol,
                 "failed" if added is None else "ok", added or 0, len(docs),
                 docs[0].published_on if docs else "-")
        failed += added is None
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
