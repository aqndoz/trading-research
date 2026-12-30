"""Fetch -> save raw (never overwrite) -> validate -> store as a new dataset version."""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .providers import Provider
from .schema import (CollectionFailure, CorporateAction, Dataset, Instrument, PriceBar,
                     ValidationIssue)
from .validation import Issue, validate_bars

log = logging.getLogger(__name__)
COLS = ["open", "high", "low", "close", "adj_close", "volume"]


@dataclass(frozen=True)
class IngestResult:
    symbol: str
    status: str            # stored | unchanged | failed
    dataset_id: int | None = None
    rows: int = 0
    issues: int = 0


def _none(v):
    return None if pd.isna(v) else float(v)


def _utc(t: datetime) -> datetime:
    """SQLite drops time zones; everything stored is UTC."""
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def save_raw(bars: pd.DataFrame, actions: pd.DataFrame, raw_dir: Path, source: str,
             symbol: str, retrieved_at: datetime) -> tuple[Path, str]:
    """Write the exact received data to a new file. Mode 'x' refuses to overwrite."""
    safe = "".join(c if c.isalnum() else "_" for c in symbol)
    d = raw_dir / source / safe
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{retrieved_at.strftime('%Y%m%dT%H%M%S%fZ')}.csv"
    text = bars.rename_axis("date").to_csv()
    if not actions.empty:
        text += "\n# actions\n" + actions.to_csv(index=False)
    data = text.encode()
    with open(path, "xb") as f:
        f.write(data)
    return path, hashlib.sha256(data).hexdigest()


def ingest_symbol(engine: Engine, provider: Provider, inst: dict, start: date,
                  end: date | None, raw_dir: Path, *, now: datetime | None = None) -> IngestResult:
    symbol = inst["symbol"]
    now = now or datetime.now(timezone.utc)
    try:
        res = provider.fetch(symbol, start, end)
        path, sha = save_raw(res.bars, res.actions, raw_dir, provider.name, symbol, now)
        issues = validate_bars(res.bars, today=now.date())
        issues += [Issue("unfinished_bar", "retrieved before this UTC day ended; hidden", d.date())
                   for d in pd.to_datetime(res.bars.index) if d.date() == _utc(now).date()]

        with Session(engine) as s:
            row = s.scalar(select(Instrument).where(Instrument.symbol == symbol))
            if row is None:
                row = Instrument(symbol=symbol, name=inst.get("name", ""),
                                 asset_type=inst["asset_type"], currency=inst.get("currency", ""))
                s.add(row)
                s.flush()
            # Compare with the LATEST version only, so a source reverting a revision is recorded.
            last = s.scalars(select(Dataset).where(Dataset.instrument_id == row.id)
                             .order_by(Dataset.retrieved_at.desc(), Dataset.id.desc())).first()
            if last is not None and last.content_sha256 == sha:
                # Same content again is a new version only if it now confirms a bar that was
                # unfinished (hidden) when first retrieved.
                seen = _utc(last.retrieved_at).date()
                if not (last.last_obs >= seen and _utc(now).date() > last.last_obs):
                    path.unlink()
                    return IngestResult(symbol, "unchanged", last.id)

            bars = res.bars[~pd.to_datetime(res.bars.index).duplicated(keep="first")]
            bars = bars.sort_index()
            ds = Dataset(instrument_id=row.id, source=res.source, frequency=res.frequency,
                         retrieved_at=_utc(now), first_obs=bars.index.min().date(),
                         last_obs=bars.index.max().date(), row_count=len(bars),
                         content_sha256=sha, raw_path=str(path), limitations=res.limitations)
            s.add(ds)
            s.flush()
            s.add_all(PriceBar(dataset_id=ds.id, instrument_id=row.id, bar_date=d.date(),
                               **{c: _none(r[c]) if c in r else None for c in COLS})
                     for d, r in bars.iterrows())
            s.add_all(CorporateAction(dataset_id=ds.id, instrument_id=row.id,
                                      action_date=a.action_date, kind=a.kind, value=a.value)
                      for a in res.actions.itertuples())
            s.add_all(ValidationIssue(dataset_id=ds.id, bar_date=i.bar_date, check=i.check,
                                      detail=i.detail) for i in issues)
            s.commit()
            return IngestResult(symbol, "stored", ds.id, len(bars), len(issues))
    except Exception as e:
        log.error("collection failed for %s: %s", symbol, e)
        with Session(engine) as s:
            s.add(CollectionFailure(symbol=symbol, source=getattr(provider, "name", "?"),
                                    error=f"{type(e).__name__}: {e}"))
            s.commit()
        return IngestResult(symbol, "failed")


def load_bars(engine: Engine, symbol: str, as_of: datetime | None = None,
              dataset_id: int | None = None) -> pd.DataFrame:
    """Bars from one dataset version. Default: latest version retrieved at or before `as_of`
    (point-in-time: what we actually held then).

    A bar dated D is visible only if it was retrieved after day D ended (UTC), and, when `as_of`
    is given, only if `as_of` is also after day D. This is deliberately conservative."""
    if as_of is not None:
        if as_of.tzinfo is None:
            raise ValueError("as_of must include a time zone")
        as_of = as_of.astimezone(timezone.utc)
    with Session(engine) as s:
        q = select(Dataset).join(Instrument).where(Instrument.symbol == symbol)
        if dataset_id is not None:
            q = q.where(Dataset.id == dataset_id)
        elif as_of is not None:
            q = q.where(Dataset.retrieved_at <= as_of)
        ds = s.scalars(q.order_by(Dataset.retrieved_at.desc())).first()
        if ds is None:
            return pd.DataFrame(columns=COLS)
        rows = s.scalars(select(PriceBar).where(PriceBar.dataset_id == ds.id)
                         .order_by(PriceBar.bar_date)).all()
        df = pd.DataFrame([{"date": r.bar_date, **{c: getattr(r, c) for c in COLS}} for r in rows])
        df = df.set_index("date") if not df.empty else pd.DataFrame(columns=COLS)
        if not df.empty:
            cutoff = _utc(ds.retrieved_at).date()
            if as_of is not None:
                cutoff = min(cutoff, as_of.date())
            df = df[pd.to_datetime(df.index) < pd.Timestamp(cutoff)]
        df.attrs["dataset_id"] = ds.id
        return df
