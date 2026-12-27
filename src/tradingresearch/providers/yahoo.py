"""yfinance provider (unofficial Yahoo Finance access; personal/educational use)."""
from __future__ import annotations

from datetime import date

import pandas as pd

from . import FetchResult

LIMITATIONS = (
    "Unofficial Yahoo Finance data via yfinance; no SLA; adjusted prices and splits may be "
    "revised retroactively; may include survivorship bias (current tickers only); index/FX series "
    "have no dividends and unreliable volume; timestamps are exchange-local dates."
)


class YahooProvider:
    name = "yfinance"

    def fetch(self, symbol: str, start: date, end: date | None) -> FetchResult:
        import yfinance as yf  # lazy: only needed on machines that collect

        raw = yf.Ticker(symbol).history(start=start.isoformat(),
                                        end=end.isoformat() if end else None,
                                        auto_adjust=False, actions=True)
        if raw is None or raw.empty:
            raise RuntimeError(f"no data returned for {symbol}")
        idx = pd.to_datetime(raw.index)
        raw.index = (idx.tz_localize(None) if idx.tz is not None else idx).normalize()
        bars = pd.DataFrame({
            "open": raw["Open"], "high": raw["High"], "low": raw["Low"], "close": raw["Close"],
            "adj_close": raw["Adj Close"] if "Adj Close" in raw else float("nan"),
            "volume": raw["Volume"],
        })
        rows = []
        if "Dividends" in raw:
            rows += [(d.date(), "dividend", float(v)) for d, v in raw["Dividends"].items() if v]
        if "Stock Splits" in raw:
            rows += [(d.date(), "split", float(v)) for d, v in raw["Stock Splits"].items() if v]
        actions = pd.DataFrame(rows, columns=["action_date", "kind", "value"])
        return FetchResult(self.name, bars, actions, LIMITATIONS)
