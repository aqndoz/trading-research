# Instructions for Claude

## The owner
Not a technical person. Use plain language. Fix glaring bugs and safety problems without asking,
and report each in a sentence. Ask before choosing data providers or changing the architecture.
Give exact commands with expected output for anything only the owner can run.

## Project
Educational research only: backtesting and simulated paper trading. No brokerage or real money.
Python package in `src/tradingresearch/`; tests in `tests/` (run `pytest -q` after every change).
Windows laptop for development, Ubuntu server (PostgreSQL in Docker) over Tailscale, New Zealand.
Never overwrite raw data, never invent values, never commit secrets (`.env`).

## Status
Phases 1-2 are written. Live Yahoo collection and the server setup are unconfirmed: check them.
Phase 3 is approved. `tr-econ` is verified on real data by the owner. `tr-filings` (SEC) is tested only
with made-up data; the owner has since verified it. `tr-yields` and oil/gold prices added.
`tr-fed` and daily scheduling added. `tr-rbnz` added (RBNZ terms: max 120 requests/hour, User-Agent `RBNZ-Automated-Agent/org/app`).
`tr-news` (GDELT) added, not yet verified live. Stats NZ deferred: CPI and GDP were not in its API
(expected 2027). Open: NZ figures (RBNZ spreadsheets?), news event classification.
News history (approved): 1) `tr-filingtext` (8-K text), then older Fed statements if a reliable
archive format is confirmed; 2) test GDELT in BigQuery on ONE month, checking query cost first.
Do not start Phase 4 until the owner approves Phase 3 as complete.
NZD/USD (Yahoo): about 5% of days have inconsistent high/low. Models use the close only; compare
with RBNZ rates before using it for currency conversion.
1. New migration 0002, append-only, every record with `available_at`; `as_of(t)` queries;
   tests proving no look-ahead. Date-only publications count from the next day.
2. US macro vintages from the Philadelphia Fed real-time data set (read its terms first).
3. SEC EDGAR filings; then Stats NZ, central bank releases, Treasury yields, commodities.
4. GDELT last. Store headlines and links, not article text.

Do NOT use FRED or ALFRED: their terms forbid storing the data and using it for machine learning.
Do not start Phase 4 until Phase 3 is approved as complete.
