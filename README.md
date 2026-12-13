# Trading Research Platform
Educational quantitative research. **Historical backtesting and simulated paper trading only** - no
brokerage connections, no real-money functionality.

Status: Phase 1 (foundation). See `docs/architecture.md`, `docs/server_setup.md`.

## Quick start
Windows: `.\scripts\setup_windows.ps1`   Ubuntu: `./scripts/setup_ubuntu.sh`
Then: `tr-check --init-db` (needs PostgreSQL reachable per `.env`) and `pytest`.

## Known limitations
- Only Phase 1 exists; no data collection yet.
- PostgreSQL/Docker steps are documented but untested; the Windows script is untested.
