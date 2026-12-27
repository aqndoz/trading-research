# Run from the repo root:  powershell -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
# Optional: pass a Python selector, e.g.  -Py "-3.13"   (default: py -3 = newest installed)
param([string]$Py = "-3")
py $Py -m venv .venv
if ($LASTEXITCODE -ne 0) { Write-Error "venv creation failed; check 'py --list'"; exit 1 }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
if ($LASTEXITCODE -ne 0) { Write-Error "install failed (very new Python versions may lack wheels: try -Py '-3.13')"; exit 1 }
# Market-data provider is only needed if you collect from this machine (normally the server does).
.\.venv\Scripts\python -m pip install -e ".[market]"
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env - edit TR_DB_HOST/TR_DB_PASSWORD" }
.\.venv\Scripts\python -m pytest -q
