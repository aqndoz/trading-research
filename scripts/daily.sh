#!/usr/bin/env bash
# Run every collector once. One failure does not stop the others.
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
exec 9>logs/daily.lock
flock -n 9 || { echo "already running"; exit 1; }
failed=""
run() { echo "== $*"; .venv/bin/"$@" || failed="$failed $1"; }
{
  date -u
  run tr-collect --start 2015-01-01
  run tr-econ
  run tr-filings
  run tr-filingtext
  run tr-yields
  run tr-fed
  run tr-rbnz
  run tr-news
  if [ -z "$failed" ]; then echo "DAILY RUN: all ok"; else echo "DAILY RUN: FAILED:$failed"; fi
} 2>&1 | tee -a logs/daily.log
