# NetOrch Platform Quick Start Guide

## 🎯 Who This Guide Is For

- You are cloning this project for the first time and want to run it locally.
- You want to understand the complete `.env` configuration and how to
  enable AI features.
- You are deploying to a new machine.

---

## 🧰 Prerequisites

Make sure the following tools are installed:

| Tool | Version | Installation |
|---|---|---|
| **Docker** | Latest Docker Desktop | https://www.docker.com/products/docker-desktop/ |
| **Docker Compose** | v2+ (bundled with Docker Desktop) | — |
| **Git** | Any recent version | https://git-scm.com/ |
| **uv** (for local dev) | Latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| **Node.js** | 20+ | https://nodejs.org/ |
| **pnpm** | 10.20+ | `npm install -g pnpm` |

> 💡 If you are using **Docker Compose only** (no local dev), you only
> need Docker and Git.

---

## 🚀 Path A: Pure Docker Compose Deployment (Simplest)

```bash
# 1. Clone the repo
git clone https://github.com/cmlung/netorch-platform.git
cd netorch-platform

# 2. Create environment files from templates
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

### 2a. Generate required security keys (REQUIRED — containers will not start without these)

`docker compose` reads `SECRET_KEY` and `ENCRYPTION_KEY` from
`backend/.env` (or the shell environment). There is **no default
fallback** — this is intentional so that a forgotten setup cannot
silently run on an insecure default. The containers will fail to start
with a clear error message if either is unset or empty.

**Generate SECRET_KEY** (JWT signing; any random ≥32-byte value):

```bash
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(32))"
```

**Generate ENCRYPTION_KEY** (encrypts credentials at rest; must be a
valid Fernet key — 44-char base64 with `=` padding. Do NOT hand-craft
one; credentials will fail to decrypt):

```bash
python3 -c "from cryptography.fernet import Fernet; print('ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

**Write them into `backend/.env`** — open the file and paste the two
output lines, overwriting the empty `SECRET_KEY=` and
`ENCRYPTION_KEY=` placeholders:

```env
# backend/.env
SECRET_KEY=<paste the token_urlsafe(32) output here>
ENCRYPTION_KEY=<paste the Fernet.generate_key() output here>
```

Both values are automatically passed to the backend container by
`docker-compose.yml` via `${SECRET_KEY:?...}` / `${ENCRYPTION_KEY:?...}`.
You do **not** need to edit any `docker-compose*.yml` file — just set
them in `backend/.env`.

> ⚠️ `backend/.env` is in `.gitignore` — never commit it.
>
> ⚠️ If you lose `ENCRYPTION_KEY` after storing credentials, you
> **cannot** decrypt them. Back it up somewhere safe (password manager,
> secret manager) separately from the repo.

### 2b. Continue with Docker Compose

```bash
# 3. Start all services
docker compose up -d

# 4. After the backend is ready, initialize the database
docker compose exec backend alembic upgrade head
docker compose exec backend python scripts/setup_test_user.py
docker compose exec backend python scripts/init_permissions.py
docker compose exec backend python scripts/init_default_roles.py

# 5. Open the browser
open http://localhost:3000    # Frontend (macOS)
```

**Default Login Account**

| Username | Password | Role |
|---|---|---|
| `admin` | `admin123` | Administrator |

> ⚠️ After first login, **go to the Profile page and change the
> password immediately**.

---

## 🛠️ Path B: Local Development Mode (Backend + Frontend on Host)

Recommended if you plan to modify code and debug. Docker only runs
PostgreSQL + Redis; the backend and frontend run on your host.

```bash
# 1. Clone and set up env files (same as above)
git clone https://github.com/cmlung/netorch-platform.git
cd netorch-platform
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local

# 2. Start PostgreSQL + Redis (via the dev compose file)
docker compose -f docker-compose.dev.yml up -d postgres redis

# 3. Initialize the backend
cd backend
uv sync                                   # install dependencies
uv run alembic upgrade head               # run migrations
uv run python scripts/setup_test_user.py
uv run python scripts/init_permissions.py
uv run python scripts/init_default_roles.py

# 4. Start the backend (terminal 1)
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 5. Start the Celery worker (terminal 2 — handles async tasks)
uv run celery -A app.core.celery_app worker --loglevel=info

# 6. Start the frontend (terminal 3)
cd ../frontend
pnpm install
pnpm dev                                  # defaults to port 3000
```

Or use the bundled convenience scripts (macOS / Windows):

```bash
# macOS — start backend + frontend in one command
python3 scripts/start_services_mac.py

# Windows
python scripts\start_services_win.py

# Stop
python3 scripts/stop_services_mac.py   # or stop_services_win.py
```

---

## 🔑 Enabling AI Chat / Review / RAG (Optional)

**Skip this section if you don't need AI features.** Core functionality
(device management, Ansible/Python execution, RBAC) works without any
AI configuration.

AI features require one of the following Claude API endpoints:

### Option 1: Official Anthropic API

1. Get an API key at https://console.anthropic.com/
2. Edit `backend/.env`:
   ```env
   ANTHROPIC_AUTH_TOKEN=sk-ant-...your-key...
   ANTHROPIC_MODEL=claude-opus-4-6-v1
   # Leave ANTHROPIC_BASE_URL unset to use the official endpoint
   ```

### Option 2: Self-hosted AWS Bedrock Gateway

```env
ANTHROPIC_AUTH_TOKEN=<your-gateway-token>
ANTHROPIC_BASE_URL=https://your-bedrock-proxy.example.com
ANTHROPIC_MODEL=us.anthropic.claude-opus-4-6-v1
```

### RAG / Embedding (Optional)

RAG search uses a local BGE-M3 model. On first startup it is
auto-downloaded from HuggingFace (about 2.3 GB); afterwards it runs
fully offline. If your network cannot reach `huggingface.co`:

```bash
# Pre-download BGE-M3 to ~/.cache/huggingface/, or set
# HF_HUB_OFFLINE=0 to relax restrictions.
huggingface-cli download BAAI/bge-m3
```

Restart backend and celery after configuring:

```bash
docker compose restart backend celery-worker
```

---

## 📦 Service Ports Overview

| Service | Port | Purpose |
|---|---|---|
| Frontend | `3000` | Next.js UI |
| Backend API | `8000` | FastAPI REST + WebSocket |
| API Docs | `8000/docs` | Swagger UI |
| PostgreSQL | `5432` | Database (with pgvector) |
| Redis | `6379` | Broker + cache + pub/sub |

---

## 🔧 Troubleshooting

### Q: `docker compose up` immediately fails with `SECRET_KEY` / `ENCRYPTION_KEY` error

Error looks like:

```
error while interpolating services.backend.environment.[]:
required variable SECRET_KEY is missing a value: ERROR — set SECRET_KEY in backend/.env
```

You forgot step 2a. Generate both keys and paste into `backend/.env`:

```bash
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(32))"
python3 -c "from cryptography.fernet import Fernet; print('ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

Append both outputs to `backend/.env` (or overwrite the empty
`SECRET_KEY=` / `ENCRYPTION_KEY=` lines already there). Then retry
`docker compose up -d`.

### Q: Backend won't start — looks like a DB connection issue

```bash
# Check that the postgres container is alive
docker compose ps postgres

# View postgres logs
docker compose logs postgres --tail=50

# Manually verify connectivity
docker compose exec postgres psql -U netorch -d netorch -c '\l'
```

### Q: Alembic migration fails

```bash
# Current revision
docker compose exec backend alembic current

# Full history
docker compose exec backend alembic history --verbose

# To start from scratch (WILL WIPE ALL DATA!)
docker compose down -v          # ⚠️ -v deletes the volume; confirm first
docker compose up -d postgres redis
sleep 5
docker compose up -d backend
docker compose exec backend alembic upgrade head
```

### Q: Frontend shows CORS errors

Confirm that `backend/.env`'s `CORS_ORIGINS` includes your frontend URL:

```env
CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]
```

Restart the backend after changes: `docker compose restart backend`.

### Q: AI Chat returns 401 / 500

Usually `ANTHROPIC_AUTH_TOKEN` is unset or invalid. Check:

```bash
docker compose exec backend env | grep ANTHROPIC
```

If the token is correct but errors persist, inspect the backend logs:

```bash
docker compose logs backend | grep -iE 'anthropic|claude'
```

### Q: RAG search is very slow or returns empty

The BGE-M3 model may take 30–60 seconds to load on first use. Confirm
that the log contains `embedding_model_loaded`. If not:

```bash
docker compose logs backend | grep -i embedding
```

### Q: `pnpm` command not found

```bash
npm install -g pnpm
# or use corepack (Node 16.9+)
corepack enable && corepack prepare pnpm@latest --activate
```

---

## 🆘 Still Stuck?

- Backend logs: `docker compose logs -f backend`
- Celery logs: `docker compose logs -f celery-worker`
- Frontend logs: `docker compose logs -f frontend`
- Browser DevTools Console (F12)
- Open a GitHub Issue: https://github.com/cmlung/netorch-platform/issues

---

Copyright (c) 2026 Lung Chiu-Ming (cmlung)
