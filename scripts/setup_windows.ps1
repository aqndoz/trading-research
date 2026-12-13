# Run from the repo root in PowerShell:  .\scripts\setup_windows.ps1
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env - edit TR_DB_HOST/TR_DB_PASSWORD" }
.\.venv\Scripts\python -m pytest -q
