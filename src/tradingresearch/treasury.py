"""US Treasury daily yields (2 and 10 year), stored in the economic tables.

A day's yield counts as known from midnight New York time after that day.
Read it with economic.as_of(engine, "UST10Y", when).
"""
from __future__ import annotations

import csv
import hashlib
import io
import logging
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import insert, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import load_settings
from .db import init_db, make_engine
from .schema import CollectionFailure, EconomicDataset, EconomicValue
from .sec import available_at

log = logging.getLogger(__name__)
SOURCE = "us_treasury"
SERIES = {"UST2Y": "2 Yr", "UST10Y": "10 Yr"}
URL = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
       "daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve"
       "&field_tdr_date_value={y}&page&_format=csv")
LIMITATIONS = "Current published values; any later corrections by Treasury are applied to history."


def download(year: int) -> bytes:
    req = urllib.request.Request(URL.format(y=year),
                                 headers={"User-Agent": "trading-research (educational)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def parse(content: bytes, column: str) -> dict:
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    if not {"Date", column} <= set(reader.fieldnames or []):
        raise ValueError("unexpected file layout")
    out = {}
    for row in reader:
        text = (row[column] or "").strip()
        if text not in ("", "N/A"):  # never fill gaps
            out[datetime.strptime(row["Date"], "%m/%d/%Y").date()] = float(text)
    return out


def ingest(engine: Engine, raw_dir: Path, *, fetch=download, first_year: int = 2015,
           now: datetime | None = None) -> dict[str, str]:
    now = now or datetime.now(timezone.utc)
    try:
        files = {y: fetch(y) for y in range(first_year, now.year + 1)}
        sha = hashlib.sha256(b"".join(files.values())).hexdigest()
        folder = raw_dir / SOURCE / now.strftime("%Y%m%dT%H%M%S%fZ")
        result = {}
        with Session(engine) as s:
            for series, column in SERIES.items():
                last = s.scalars(select(EconomicDataset).where(EconomicDataset.series == series)
                                 .order_by(EconomicDataset.id.desc())).first()
                if last is not None and last.content_sha256 == sha:
                    result[series] = "unchanged"
                    continue
                if not folder.exists():
                    folder.mkdir(parents=True)
                    for year, body in files.items():
                        with open(folder / f"{year}.csv", "xb") as f:
                            f.write(body)
                values = {}
                for body in files.values():
                    values.update(parse(body, column))
                if not values:
                    raise ValueError("no data found")
                ds = EconomicDataset(series=series, source=SOURCE, retrieved_at=now,
                                     content_sha256=sha, raw_path=str(folder),
                                     limitations=LIMITATIONS)
                s.add(ds)
                s.flush()
                s.execute(insert(EconomicValue), [
                    dict(dataset_id=ds.id, period=d, vintage="daily",
                         available_at=available_at(d), value=v) for d, v in values.items()])
                result[series] = f"stored ({len(values)} days, latest {max(values)})"
            s.commit()
        return result
    except Exception as e:
        log.error("collection failed: %s", e)
        with Session(engine) as s:
            s.add(CollectionFailure(symbol="TREASURY", source=SOURCE,
                                    error=f"{type(e).__name__}: {e}"))
            s.commit()
        return {series: "failed" for series in SERIES}


def main() -> int:
    s = load_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s: %(message)s")
    engine = make_engine(s)
    init_db(engine)
    result = ingest(engine, s.data_dir / "raw")
    for series, status in result.items():
        log.info("%-7s %s", series, status)
    return 1 if "failed" in result.values() else 0


if __name__ == "__main__":
    sys.exit(main())
