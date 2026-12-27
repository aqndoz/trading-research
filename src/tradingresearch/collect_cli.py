"""`tr-collect`: download the universe into raw files + database."""
from __future__ import annotations

import argparse
import logging
import sys
import tomllib
from datetime import date

from .config import load_settings
from .db import init_db, make_engine
from .ingest import ingest_symbol


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Collect daily market data")
    p.add_argument("--universe", default="config/universe.toml")
    p.add_argument("--start", default="2010-01-01")
    p.add_argument("--end", default=None)
    p.add_argument("--symbol", action="append", help="limit to these symbols")
    a = p.parse_args(argv)

    s = load_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    with open(a.universe, "rb") as f:
        insts = tomllib.load(f)["instrument"]
    if a.symbol:
        insts = [i for i in insts if i["symbol"] in a.symbol]
    from .providers.yahoo import YahooProvider
    engine = make_engine(s)
    init_db(engine)
    end = date.fromisoformat(a.end) if a.end else None
    failed = 0
    for inst in insts:
        r = ingest_symbol(engine, YahooProvider(), inst, date.fromisoformat(a.start), end,
                          s.data_dir / "raw")
        logging.info("%-10s %-9s rows=%s issues=%s", r.symbol, r.status, r.rows, r.issues)
        failed += r.status == "failed"
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
