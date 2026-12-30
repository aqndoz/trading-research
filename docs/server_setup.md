# Ubuntu server setup (run these on the server; untested here - no Docker in my sandbox)
```bash
sudo apt-get install -y docker.io docker-compose-v2 git
sudo usermod -aG docker $USER      # re-login afterwards
tailscale ip -4                    # put this in .env as TR_TAILSCALE_IP
git clone <your-repo> trading-research && cd trading-research
./scripts/setup_ubuntu.sh
docker compose up -d postgres
docker compose ps                  # should show "healthy"
.venv/bin/tr-check --init-db
```
From Windows (after editing `.env`: TR_DB_HOST = server Tailscale name):
```powershell
.\.venv\Scripts\tr-check --init-db
```

## Daily collection
`scripts/install_schedule.sh` adds a cron entry that runs `scripts/daily.sh`; output goes to `logs/daily.log`.
`tr-fed` stores Federal Reserve release headlines (recent feed only, so history builds from first run).
