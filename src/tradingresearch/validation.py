"""Pure data-quality checks. They FLAG problems; they never repair or invent data."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

PRICE_COLS = ["open", "high", "low", "close", "adj_close"]


@dataclass(frozen=True)
class Issue:
    check: str
    detail: str
    bar_date: date | None = None


def validate_bars(df: pd.DataFrame, *, today: date | None = None,
                  max_gap_days: int = 5, max_abs_return: float = 0.25) -> list[Issue]:
    """df: index = observation date (as received, unsorted/duplicates allowed),
    columns subset of open/high/low/close/adj_close/volume."""
    today = today or date.today()
    out: list[Issue] = []
    if df.empty:
        return [Issue("empty", "no rows returned")]
    idx = pd.to_datetime(df.index)

    if not idx.is_monotonic_increasing:
        out.append(Issue("date_order", "dates are not in ascending order"))
    for d in idx[idx.duplicated(keep="first")]:
        out.append(Issue("duplicate", "duplicate observation date", d.date()))
    for d in idx[idx.date > today]:
        out.append(Issue("future_date", "observation date is in the future", d))

    clean = df[~idx.duplicated(keep="first")].copy()
    clean.index = pd.to_datetime(clean.index)
    clean = clean.sort_index()

    for col in PRICE_COLS + ["volume"]:
        if col in clean:
            for d in clean.index[clean[col].isna()]:
                out.append(Issue("missing_value", f"{col} is missing", d.date()))
            neg = clean[col] < 0 if col == "volume" else clean[col] <= 0
            for d in clean.index[neg.fillna(False)]:
                out.append(Issue("non_positive", f"{col} <= 0", d.date()))

    if {"open", "high", "low", "close"} <= set(clean.columns):
        hi = clean[["open", "close", "low"]].max(axis=1)
        lo = clean[["open", "close", "high"]].min(axis=1)
        for d in clean.index[(clean["high"] < hi) | (clean["low"] > lo)]:
            out.append(Issue("ohlc_inconsistent", "high/low do not bound open/close", d.date()))

    gaps = clean.index.to_series().diff().dt.days
    for d in gaps.index[gaps > max_gap_days]:
        out.append(Issue("gap", f"{int(gaps[d])} calendar days since previous observation", d.date()))

    px = clean["adj_close"] if "adj_close" in clean and clean["adj_close"].notna().any() \
        else clean.get("close")
    if px is not None:
        ret = px.pct_change()
        for d in ret.index[ret.abs() > max_abs_return]:
            out.append(Issue("large_move", f"return {ret[d]:+.1%} exceeds {max_abs_return:.0%}", d.date()))
    return out
