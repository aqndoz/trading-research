# Trading Research Platform
Educational quantitative research. **Historical backtesting and simulated paper trading only** - no
brokerage connections, no real-money functionality.

Status: Phase 2 (market data collection) built; Phase 1 verified on your machines. See `docs/architecture.md`, `docs/server_setup.md`.

## Quick start
Windows: `.\scripts\setup_windows.ps1`   Ubuntu: `./scripts/setup_ubuntu.sh`
Then: `tr-check --init-db` (needs PostgreSQL reachable per `.env`) and `pytest`.

## Collecting data (Phase 2)
```
tr-check --init-db                      # applies migrations (safe to repeat)
tr-collect --start 2015-01-01           # whole universe in config/universe.toml
tr-collect --symbol AAPL --start 2020-01-01
```
Run on the server. See `docs/database_schema.md`.

## Known limitations
- yfinance is unofficial; the live provider is untested (no internet to Yahoo in my sandbox).
- No news/economic data yet (Phase 3). Currency conversion is stored as a raw FX series only.
- Universe is US-listed shares only; survivorship bias exists (current large caps).
- PostgreSQL/Docker steps are documented but untested; the Windows script is untested.
