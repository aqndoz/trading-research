# Database schema (migration 0001)
Managed by Alembic (`src/tradingresearch/migrations`). Apply with `tr-check --init-db`.
Rows in `price_bars`, `corporate_actions`, `validation_issues` are **append-only**; a new retrieval
creates a new `datasets` row, so earlier versions are never altered.

| Table | Purpose |
|---|---|
| instruments | symbol, name, asset_type (equity/index/fx), currency |
| datasets | one retrieval: source, frequency, **retrieved_at**, first/last observation, row count, SHA-256 of raw file, raw file path, **limitations** |
| price_bars | **bar_date** (observation date) + open/high/low/close/adj_close/volume; NULL = not provided by source (never filled) |
| corporate_actions | dividends and splits per dataset |
| validation_issues | flags from validation (check name, date, detail) |
| collection_failures | every failed fetch, with error text |
| schema_info | Phase 1 leftover (kept; Alembic's `alembic_version` is authoritative) |

Provenance mapping: source/retrieval timestamp/frequency/limitations -> `datasets`; observation timestamp
-> `price_bars.bar_date`; instrument identifier -> `instruments.symbol`.

Raw files: `data/raw/<source>/<symbol>/<UTC timestamp>.csv`, created exclusively (never overwritten).

## Validation checks (`validation.py`)
empty, date_order, duplicate, future_date, missing_value, non_positive, ohlc_inconsistent,
gap (> 5 calendar days; holidays are not modelled), large_move (> 25% daily; threshold configurable).
Checks flag only. Duplicate dates are stored once (first kept); the raw file keeps everything.

## Point-in-time (market data only so far)
`load_bars(engine, symbol, as_of=...)` returns the dataset version retrieved at or before `as_of`, with
observations after `as_of` removed. Caveat: it relies on retrieval time, so history before your first
collection is "as revised today", not as originally published.

## Visibility rule for price bars
`load_bars` shows a bar dated D only if it was retrieved after D ended (UTC) and `as_of` (which
must include a time zone) is after D. Unfinished bars stay stored and are flagged `unfinished_bar`.

## Economic data (migration 0002)
`economic_datasets` (one download per series) and `economic_values` (a row only when a vintage
changed a period's value). `economic.as_of(engine, series, when)` returns the series as published by
`when`. Availability is late on purpose: monthly vintages count from the next month, quarterly from
the quarter's third month. Source terms: informational, educational and research use.

## Documents (migration 0003)
`documents` holds SEC filing metadata and links. `sec.documents_as_of(engine, when)` returns what was
known at `when`: a filing counts from midnight New York time after its filing date, because the API
timestamp is unreliable. Companies that changed legal entity may have shorter histories.

## Treasury yields
`tr-yields` stores UST2Y and UST10Y in the economic tables; known from the next day (New York).

## World news
`tr-news` stores GDELT headlines and links for the topics in `config/news.toml` (last 3 days each run).
Source: The GDELT Project. Times are when GDELT first saw an item. No event classification yet.

## Filing text (migration 0004)
`tr-filingtext` stores the text of 8-K filings and their EX-99 exhibits in `document_texts`.
`filingtext.texts_as_of(engine, when)` uses the filing's availability date. Kept private for research.
