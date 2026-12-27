#!/usr/bin/env bash
set -euo pipefail
sudo apt-get update && sudo apt-get install -y python3-venv python3-pip git
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev,market]"
[ -f .env ] || { cp .env.example .env; echo "Created .env - edit passwords and TR_TAILSCALE_IP"; }
pytest -q
