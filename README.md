# NetOrch - Network Orchestration Platform

English | [正體中文](README_ZH.md)

NetOrch is a network automation orchestration platform for executing and managing automated tasks on network devices.

## 🎯 Core Features

- 🖥️ **Device Management**: Manage network devices, credentials, API keys, and device groups
- 🤖 **Automation Execution**: Run Ansible playbooks and Python scripts
- 📝 **Code Editor**: Built-in Monaco Editor with Python and Ansible YAML support
- 📊 **Execution Tracking**: Deployment time and result tracking
- 🔄 **Reusable Tasks**: Task templates and scheduled execution support
- 👥 **RBAC**: Complete role-based access control system

## 🎯 Supported Devices

- Cisco Switches/Routers
- Arista Switch
- Juniper Mist AP
- Meraki Switch *(planned)*

## 🛠️ Tech Stack

### Backend

- **Framework**: FastAPI + Uvicorn
- **Database**: PostgreSQL 16 + Redis 7
- **ORM**: SQLAlchemy 2.0 (Async)
- **Task Queue**: Celery
- **Security**: Cryptography (Fernet) encryption
- **Network**: netmiko, napalm, pyeapi, ansible-runner

### Frontend

- **Framework**: Next.js 15 (App Router) + React 18 + TypeScript
- **Styling**: Tailwind CSS
- **UI Components**: shadcn/ui
- **State Management**: React Query + Zustand
- **Code Editor**: Monaco Editor
- **Package Manager**: pnpm

## 📁 Project Structure

```
netorch-platform/
├── backend/                  # FastAPI backend
│   ├── app/
│   │   ├── api/             # API routes
│   │   ├── core/            # Core configuration
│   │   ├── models/          # SQLAlchemy models
│   │   ├── schemas/         # Pydantic schemas
│   │   ├── services/        # Business logic
│   │   ├── executors/       # Task executors
│   │   ├── connectors/      # Device connectors
│   │   └── tasks/           # Celery tasks
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── .env.example
├── frontend/                 # Next.js frontend
│   ├── src/
│   │   ├── app/            # Next.js App Router
│   │   ├── components/     # React components
│   │   ├── lib/            # Utilities
│   │   ├── hooks/          # Custom hooks
│   │   ├── types/          # TypeScript types
│   │   └── contexts/       # React contexts
│   ├── public/             # Static assets
│   ├── Dockerfile
│   ├── package.json
│   └── .env.example
├── docker-compose.yml        # Default compose config
├── docker-compose.dev.yml    # Development config
├── docker-compose.prod.yml   # Production config
├── LICENSE
├── README.md
└── CONTRIBUTING.md
```

## 🚀 Quick Start

### Prerequisites

- **Docker** and **Docker Compose**
- **Git**

### Option 1: One-Command Setup (Recommended)

```bash
# 1. Clone the repository
git clone https://github.com/cmlung/netorch-platform.git
cd netorch-platform

# 2. Copy environment variable templates
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local

# 3. Start all services with Docker Compose
docker compose up -d
```

### Option 2: Step-by-Step Service Installation

If you prefer to start services individually or troubleshoot issues:

#### Step 1: Start Database Services

```bash
# Start PostgreSQL
docker compose up -d postgres

# Verify PostgreSQL is running
docker compose logs postgres

# Start Redis
docker compose up -d redis

# Verify Redis is running
docker compose logs redis
```

#### Step 2: Start Backend Service

```bash
# Build and start backend (depends on database services)
docker compose up -d backend

# Check backend logs
docker compose logs -f backend

# Verify backend is healthy
curl http://localhost:8000/health
```

#### Step 3: Start Frontend Service

```bash
# Build and start frontend
docker compose up -d frontend

# Check frontend logs
docker compose logs -f frontend
```

#### Step 4: Verify All Services

```bash
# Check all running services
docker compose ps

# View all logs
docker compose logs
```

### Service Access

- 🌐 **Frontend**: http://localhost:3000
- 📄 **Backend API**: http://localhost:8000/docs
- 🗄️ **PostgreSQL**: localhost:5432 (netorch/netorch)
- 🔴 **Redis**: localhost:6379

### Stop Services

```bash
# Stop all services
docker compose down

# Stop specific service
docker compose stop <service-name>

# Stop and remove volumes (⚠️ This will delete all data)
docker compose down -v
```

### Development Mode

For development with hot reload:

```bash
# Start with development configuration
docker compose -f docker-compose.dev.yml up -d
```

### Production Deployment

```bash
# Production deployment
docker compose -f docker-compose.prod.yml up -d
```

## 🔐 Required Setup: Generate Security Keys

**Before running `docker compose up`**, you must generate two keys and
write them into `backend/.env`. The compose files intentionally have
**no default fallback** — services will refuse to start with a clear
error message if either key is unset, which is the safest behavior for
a project that handles network credentials.

### Step 1 — Create the env files

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

### Step 2 — Generate the keys

```bash
# SECRET_KEY — used to sign JWT session tokens
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(32))"

# ENCRYPTION_KEY — used to encrypt credentials at rest. MUST be a valid
# Fernet key (44-char base64 with '='). Do NOT hand-craft one.
python3 -c "from cryptography.fernet import Fernet; print('ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

### Step 3 — Write them into `backend/.env`

Open `backend/.env` and paste the two output lines, overwriting the
empty `SECRET_KEY=` and `ENCRYPTION_KEY=` placeholders:

```env
# backend/.env (excerpt)
SECRET_KEY=<the token_urlsafe(32) output>
ENCRYPTION_KEY=<the Fernet.generate_key() output>
```

Both values propagate to the backend container automatically through
`docker-compose.yml`'s `${SECRET_KEY:?...}` / `${ENCRYPTION_KEY:?...}`
substitution. You do **not** need to edit any `docker-compose*.yml`.

> ⚠️ **`backend/.env` is in `.gitignore` — never commit it.**
>
> ⚠️ **Back up `ENCRYPTION_KEY` separately from the repo** (e.g.
> password manager, secret manager). If lost, stored credentials
> cannot be decrypted.

## 🚀 First-Time Setup After Services Start

Once the containers are running, initialize the database and seed the
default roles / permissions / admin account:

```bash
# 1. Run database migrations
docker compose exec backend alembic upgrade head

# 2. Seed permissions, default roles, and the admin user
docker compose exec backend python scripts/setup_test_user.py
docker compose exec backend python scripts/init_permissions.py
docker compose exec backend python scripts/init_default_roles.py
```

After this, log in with the default admin account (see next section)
and **immediately change the password** via the Profile page.

## 🤖 Enabling AI Features (Optional)

The AI Chat, AI Review, and RAG search features are gated behind an
Anthropic Claude credential. **Basic features (device management,
RBAC, Ansible/Python execution) work without AI configuration** —
skip this section if you don't need them.

### Option 1: Official Anthropic API

1. Get an API key at https://console.anthropic.com/
2. Add to `backend/.env`:
   ```env
   ANTHROPIC_AUTH_TOKEN=sk-ant-...your-key...
   ANTHROPIC_MODEL=claude-opus-4-6-v1
   # Leave ANTHROPIC_BASE_URL unset to use the official endpoint
   ```

### Option 2: Self-hosted AWS Bedrock gateway

Point to your proxy via `ANTHROPIC_BASE_URL`:

```env
ANTHROPIC_AUTH_TOKEN=<your-gateway-token>
ANTHROPIC_BASE_URL=https://your-bedrock-proxy.example.com
ANTHROPIC_MODEL=us.anthropic.claude-opus-4-6-v1
```

### RAG / Embedding Model

RAG search uses a local **BGE-M3** model (~2.3 GB) auto-downloaded from
HuggingFace on first backend startup. After download it runs fully
offline. If your network blocks `huggingface.co`, pre-download:

```bash
pip install huggingface_hub
huggingface-cli download BAAI/bge-m3
```

Then restart the backend and celery worker.

Restart to pick up changes:

```bash
docker compose restart backend celery-worker
```

See [`backend/.env.example`](backend/.env.example) for the complete
list of tunables (chunk size, vector search thresholds, AI review
token limits, etc.).

## 📚 Default Account

| Username | Password | Role          |
| -------- | -------- | ------------- |
| admin    | admin123 | Administrator |

> ⚠️ **Please change the default password immediately** after first
> login. The default credentials are for bootstrap only.

## 📖 Documentation

- [QUICKSTART.md](QUICKSTART.md) - Detailed setup guide with troubleshooting
- [CONTRIBUTING.md](CONTRIBUTING.md) - Bug reports, security disclosure policy
- [COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md) - Commercial licensing terms

## 🔧 Common Commands

```bash
# Start all services
docker compose up -d

# Stop all services  
docker compose down

# View running containers
docker ps

# View logs
docker compose logs -f

# Rebuild and restart
docker compose up -d --build

# Development mode
docker compose -f docker-compose.dev.yml up -d

# Production mode
docker compose -f docker-compose.prod.yml up -d
```

## 🤝 Contributions

This project does **not currently accept external code contributions**
(pull requests). This preserves our ability to offer commercial licensing
to users who cannot adopt AGPL v3 without the complexity of a Contributor
License Agreement.

We welcome:

- **Bug reports** and **feature requests** via [GitHub Issues](https://github.com/cmlung/netorch-platform/issues)
- **Discussions** about use cases and roadmap
- **Security reports** — please email cmlung@gmail.com privately

See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

## 📄 License

NetOrch Platform is **dual-licensed**:

- **[AGPL v3](./LICENSE)** — for open source use. If you modify this
  software and make it available over a network (e.g. as a web service),
  you must provide the complete corresponding source code to those users
  under the same AGPL v3 terms.
- **[Commercial License](./COMMERCIAL_LICENSE.md)** — for closed-source,
  proprietary, or internal enterprise use. Contact
  [cmlung@gmail.com](mailto:cmlung@gmail.com) for commercial licensing.

Copyright (c) 2026 Lung Chiu-Ming (cmlung). All rights reserved.

## 📧 Contact

- GitHub: https://github.com/cmlung/netorch-platform
- Issues: https://github.com/cmlung/netorch-platform/issues
- Commercial licensing: cmlung@gmail.com
