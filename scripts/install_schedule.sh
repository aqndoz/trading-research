#!/usr/bin/env bash
# Schedule daily.sh once a day, about 01:30 UTC (after the US market day). Safe to re-run.
set -e
script="$(cd "$(dirname "$0")" && pwd)/daily.sh"
chmod +x "$script"
at=$(date -d '01:30 UTC' '+%M %H')
{ crontab -l 2>/dev/null | grep -vF "$script" || true; echo "$at * * * \"$script\" >/dev/null"; } | crontab -
echo "Scheduled:"; crontab -l | grep -F "$script"
