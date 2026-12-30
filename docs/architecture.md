# Architecture (Phase 1)

## Machine roles
| Task | Windows (dev) | Ubuntu (server) |
|---|---|---|
| Editing, notebooks, Streamlit dashboard, unit tests | yes | optional |
| PostgreSQL | client only | **hosts it** (Docker) |
| Scheduled data collection (Phase 2+) | no | **yes** (cron/systemd) |
| Long backtests / evolution runs (Phase 6-7) | small runs | **yes** |
| Git | clone + push | clone + pull |

Windows connects to PostgreSQL over Tailscale (`TR_DB_HOST=<server tailscale name>`). Same code, same
env-var names on both; only `.env` differs.

## Workflow
Develop on Windows -> commit/push to a Git remote (or a bare repo on the server over Tailscale SSH) ->
`git pull` on the server -> run jobs there. Raw data lives only on the server; it is never committed.

## Security
- PostgreSQL port bound to the Tailscale IP (or localhost), never 0.0.0.0, no router port-forwarding.
- Credentials only in `.env` (git-ignored) or real environment variables.
- Note: `ufw` rules do NOT filter ports published by Docker. The protection for PostgreSQL is the
  bind address (`TR_TAILSCALE_IP`). Check with `sudo ss -ltnp | grep 5432`: never `0.0.0.0`.

## Layout decision (needs your approval)
Python code lives in `src/tradingresearch/`. The top-level directories from your brief
(`models/`, `evolution/` ...) currently hold only placeholders. Option A: keep them as docs/config homes
and put code in the package (e.g. `src/tradingresearch/models/`). Option B: make the top-level
directories the importable packages. Recommendation: **A** (standard, testable, avoids import-path problems).

## Database (Phase 1)
Single table `schema_info(key, value, updated_at)`. Schema migrations (Alembic) are proposed for Phase 2.
