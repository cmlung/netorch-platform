# scripts/ — Service Management Helpers

This directory contains convenience scripts for starting, stopping, and
restarting the NetOrch Platform backend and frontend in **local
development mode**.

If you are using pure Docker Compose mode (`docker compose up -d`),
**you do not need these scripts** — refer to
[../QUICKSTART.md](../QUICKSTART.md) instead.

## 🛠️ When to Use

These scripts assume:

- PostgreSQL and Redis run in Docker (`docker-compose.dev.yml`)
- The backend runs on the host (uvicorn + uv)
- The frontend runs on the host (`pnpm dev`)

## 📜 Script Inventory

| Script | Purpose | Platform |
|---|---|---|
| `start_services_mac.py` | Start backend + frontend with health checks | macOS / Linux |
| `start_services_win.py` | Same as above | Windows |
| `stop_services_mac.py` | Stop local backend + frontend processes | macOS / Linux |
| `stop_services_win.py` | Same as above | Windows |
| `restart_services_mac.py` | stop + start | macOS / Linux |

## 🚀 Usage

### Start

```bash
# 1. Ensure PostgreSQL + Redis are running (if not already)
docker compose -f docker-compose.dev.yml up -d postgres redis

# 2. Start backend + frontend
python3 scripts/start_services_mac.py            # macOS / Linux
python scripts\start_services_win.py             # Windows
```

The script will:

1. Check that Docker, uv, and pnpm are installed
2. Verify PostgreSQL is listening on port 5432
3. Start the backend (uvicorn, port 8000)
4. Start the frontend (pnpm dev, port 3001)
5. Print the URLs once both services are ready

### Stop

```bash
python3 scripts/stop_services_mac.py             # macOS / Linux
python scripts\stop_services_win.py              # Windows
```

### Restart

```bash
python3 scripts/restart_services_mac.py
```

## ⚙️ Customizing Ports

Constants at the top of each script can be changed:

```python
BACKEND_PORT = 8000
FRONTEND_PORT = 3001
```

If you need to coexist with other local services, switch to non-
conflicting ports. **Remember to update `frontend/.env.local`'s
`NEXT_PUBLIC_API_URL` accordingly.**

## 🆘 Troubleshooting

### Script stuck in a health check

Usually the backend is not listening on the expected port. Open another
terminal:

```bash
# Tail the backend log
tail -f backend/backend.log      # if the script writes logs
# Or run the backend manually to see errors inline
cd backend && uv run uvicorn app.main:app --reload
```

### Services didn't shut down cleanly

```bash
# macOS / Linux
lsof -ti:8000,3001 | xargs kill -9

# Windows (PowerShell)
Get-NetTCPConnection -LocalPort 8000,3001 | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

### I just want pure Docker mode

These scripts are for **local development**. If you want the full stack
in Docker (backend + frontend in containers), simply run:

```bash
docker compose up -d
```

You don't need these scripts.

---

Copyright (c) 2026 Lung Chiu-Ming (cmlung)
