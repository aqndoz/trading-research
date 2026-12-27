from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

import pandas as pd


@dataclass
class FetchResult:
    source: str
    bars: pd.DataFrame        # index=date, cols open high low close adj_close volume (as received)
    actions: pd.DataFrame     # cols: action_date, kind ('dividend'|'split'), value
    limitations: str = ""
    frequency: str = "1d"


class Provider(Protocol):
    name: str

    def fetch(self, symbol: str, start: date, end: date | None) -> FetchResult: ...
