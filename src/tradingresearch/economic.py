"""US macro data from the Philadelphia Fed Real-Time Data Set, stored point-in-time.

Each spreadsheet has one row per period and one column per vintage (what was published then).
Headers give only the vintage month or quarter, so availability is deliberately LATE:
monthly vintage -> 1st of the next month; quarterly -> 1st of the quarter's third month.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import logging
import re
import sys
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

import openpyxl
import pandas as pd
from sqlalchemy import insert, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import load_settings
from .db import init_db, make_engine
from .schema import CollectionFailure, EconomicDataset, EconomicValue

log = logging.getLogger(__name__)
SOURCE = "philadelphiafed_rtdsm"
BASE_URL = ("https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/"
            "real-time-data/data-files/xlsx/")
SERIES = {  # code: file name
    "ROUTPUT": "routputMvQd.xlsx",  # real GDP
    "EMPLOY": "employMvMd.xlsx",    # nonfarm payrolls
    "PCPI": "pcpiMvMd.xlsx",        # consumer price index
    "RUC": "rucQvMd.xlsx",          # unemployment rate (quarterly vintages only)
}
LIMITATIONS = (
    "Informational/educational/research use. Availability dates are conservative (weeks late). "
    "Levels are rebased between vintages: never compare values across different as_of dates."
)


def _available_at(label: str, series: str, this_year: int) -> datetime:
    m = re.fullmatch(rf"{series}(\d\d)([MQ])(\d\d?)", label.strip().upper())
    if not m:
        raise ValueError(f"unrecognised vintage column {label!r}")
    year, kind, n = 2000 + int(m[1]), m[2], int(m[3])
    if year > this_year + 1:
        year -= 100
    if not 1 <= n <= (12 if kind == "M" else 4):
        raise ValueError(f"unrecognised vintage column {label!r}")
    month = n + 1 if kind == "M" else n * 3
    if month == 13:
        year, month = year + 1, 1
    return datetime(year, month, 1, tzinfo=timezone.utc)


def _period(label) -> date:
    m = re.fullmatch(r"(\d{4}):(Q?)(\d\d?)", str(label).strip().upper())
    if not m:
        raise ValueError(f"unrecognised period {label!r}")
    n = int(m[3])
    return date(int(m[1]), n * 3 - 2 if m[2] else n, 1)


def _number(v) -> float | None:
    if v is None or str(v).strip() in ("", "#N/A"):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    raise ValueError(f"unexpected cell value {v!r}")  # never guess


def parse(content: bytes, series: str, this_year: int) -> list[dict]:
    """Return only changes: (period, vintage, available_at, value)."""
    book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    rows = book.worksheets[0].iter_rows(values_only=True)
    header = next(rows)
    if str(header[0]).strip().upper() != "DATE":
        raise ValueError("first column is not DATE")
    cols = sorted((_available_at(str(h), series, this_year), i, str(h))
                  for i, h in enumerate(header) if i and h)
    out = []
    for row in rows:
        if not row or row[0] in (None, ""):
            continue
        period, last = _period(row[0]), None
        for available_at, i, vintage in cols:
            value = _number(row[i] if i < len(row) else None)
            if value != last:
                out.append(dict(period=period, vintage=vintage, available_at=available_at,
                                value=value))
                last = value
    if not out:
        raise ValueError("no data found")
    return out


def download(series: str) -> bytes:
    req = urllib.request.Request(BASE_URL + SERIES[series],
                                 headers={"User-Agent": "trading-research (educational)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        content = r.read()
    if content[:2] != b"PK":
        raise ValueError("download is not a spreadsheet")
    return content


def ingest(engine: Engine, series: str, raw_dir: Path, *, fetch=download,
           now: datetime | None = None) -> str:
    """Returns 'stored', 'unchanged' or 'failed'."""
    now = now or datetime.now(timezone.utc)
    try:
        content = fetch(series)
        sha = hashlib.sha256(content).hexdigest()
        with Session(engine) as s:
            last = s.scalars(select(EconomicDataset).where(EconomicDataset.series == series)
                             .order_by(EconomicDataset.id.desc())).first()
            if last is not None and last.content_sha256 == sha:
                return "unchanged"
            folder = raw_dir / SOURCE / series
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{now.strftime('%Y%m%dT%H%M%S%fZ')}.xlsx"
            with open(path, "xb") as f:  # never overwrite raw data
                f.write(content)
            values = parse(content, series, now.year)
            ds = EconomicDataset(series=series, source=SOURCE, retrieved_at=now,
                                 content_sha256=sha, raw_path=str(path),
                                 limitations=LIMITATIONS)
            s.add(ds)
            s.flush()
            s.execute(insert(EconomicValue), [dict(v, dataset_id=ds.id) for v in values])
            s.commit()
        return "stored"
    except Exception as e:
        log.error("collection failed for %s: %s", series, e)
        with Session(engine) as s:
            s.add(CollectionFailure(symbol=series, source=SOURCE, error=f"{type(e).__name__}: {e}"))
            s.commit()
        return "failed"


def as_of(engine: Engine, series: str, when: datetime,
          dataset_id: int | None = None) -> pd.Series:
    """The series exactly as published by `when`. Uses the latest download unless pinned."""
    if when.tzinfo is None:
        raise ValueError("as_of needs a time zone")
    with Session(engine) as s:
        if dataset_id is None:
            dataset_id = s.scalar(select(EconomicDataset.id)
                                  .where(EconomicDataset.series == series)
                                  .order_by(EconomicDataset.id.desc()).limit(1))
        rows = s.execute(select(EconomicValue.period, EconomicValue.value)
                         .where(EconomicValue.dataset_id == dataset_id,
                                EconomicValue.available_at <= when.astimezone(timezone.utc))
                         .order_by(EconomicValue.available_at)).all()
    latest = {period: value for period, value in rows}
    return pd.Series({p: v for p, v in sorted(latest.items()) if v is not None},
                     name=series, dtype=float)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Collect US economic data")
    p.add_argument("--series", action="append", choices=list(SERIES))
    a = p.parse_args(argv)
    s = load_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s: %(message)s")
    engine = make_engine(s)
    init_db(engine)
    failed = 0
    for series in a.series or SERIES:
        status = ingest(engine, series, s.data_dir / "raw")
        log.info("%-8s %s", series, status)
        failed += status == "failed"
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
