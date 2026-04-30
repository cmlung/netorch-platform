# NetOrch - Network Orchestration Platform

[English](README.md) | 正體中文

NetOrch 是一個網路自動化 orchestration 平台，用於執行和管理網路設備的自動化任務。

## 🎯 核心功能

- 🖥️ **設備管理**: 管理網路設備、憑證、API Keys 和 Device Groups
- 🤖 **自動化執行**: 執行 Ansible playbook 和 Python script
- 📝 **Code Editor**: 內建 Monaco Editor 支援 Python 和 Ansible YAML 編輯
- 📊 **執行追蹤**: Deploy 時間與結果追蹤
- 🔄 **可重複執行**: 支援任務模板和排程執行
- 👥 **RBAC 權限管理**: 完整的角色與權限控制系統

## 🎯 支援設備

- Cisco Switches/Routers
- Arista Switch
- Juniper Mist AP
- Meraki Switch *(規劃中)*

## 📁 專案結構

```
netorch-platform/
├── backend/                  # FastAPI 後端
│   ├── app/
│   │   ├── api/             # API 路由
│   │   ├── core/            # 核心配置
│   │   ├── models/          # SQLAlchemy 模型
│   │   ├── schemas/         # Pydantic 結構
│   │   ├── services/        # 業務邏輯
│   │   ├── executors/       # 任務執行器
│   │   ├── connectors/      # 設備連接器
│   │   └── tasks/           # Celery 任務
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── .env.example
├── frontend/                 # Next.js 前端
│   ├── src/
│   │   ├── app/            # Next.js App Router
│   │   ├── components/     # React 組件
│   │   ├── lib/            # 工具函數
│   │   ├── hooks/          # 自定義 hooks
│   │   ├── types/          # TypeScript 類型
│   │   └── contexts/       # React contexts
│   ├── public/             # 靜態資源
│   ├── Dockerfile
│   ├── package.json
│   └── .env.example
├── docker-compose.yml        # 預設 compose 配置
├── docker-compose.dev.yml    # 開發環境配置
├── docker-compose.prod.yml   # 生產環境配置
├── LICENSE
├── README.md
└── CONTRIBUTING.md
```

## 🛠️ 技術棧

### 後端

- **Framework**: FastAPI + Uvicorn
- **Database**: PostgreSQL 16 + Redis 7
- **ORM**: SQLAlchemy 2.0 (Async)
- **Task Queue**: Celery
- **Security**: Cryptography (Fernet) 加密
- **Network**: netmiko, napalm, pyeapi, ansible-runner

### 前端

- **Framework**: Next.js 15 (App Router) + React 18 + TypeScript
- **Styling**: Tailwind CSS
- **UI Components**: shadcn/ui
- **State Management**: React Query + Zustand
- **Code Editor**: Monaco Editor
- **Package Manager**: pnpm

## 🚀 快速開始

### 前置需求

- **Docker** 和 **Docker Compose**
- **Git**

### 方案一：一鍵安裝（推薦）

```bash
# 1. Clone 專案
git clone https://github.com/cmlung/netorch-platform.git
cd netorch-platform

# 2. 複製環境變數範本
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local

# 3. 使用 Docker Compose 啟動所有服務
docker compose up -d
```

### 方案二：逐步安裝服務

如果您希望逐一啟動服務或進行故障排除：

#### 步驟 1：啟動資料庫服務

```bash
# 啟動 PostgreSQL
docker compose up -d postgres

# 驗證 PostgreSQL 運行狀態
docker compose logs postgres

# 啟動 Redis
docker compose up -d redis

# 驗證 Redis 運行狀態
docker compose logs redis
```

#### 步驟 2：啟動後端服務

```bash
# 建構並啟動後端（依賴資料庫服務）
docker compose up -d backend

# 查看後端日誌
docker compose logs -f backend

# 驗證後端健康狀態
curl http://localhost:8000/health
```

#### 步驟 3：啟動前端服務

```bash
# 建構並啟動前端
docker compose up -d frontend

# 查看前端日誌
docker compose logs -f frontend
```

#### 步驟 4：驗證所有服務

```bash
# 檢查所有運行中的服務
docker compose ps

# 查看所有日誌
docker compose logs
```

### 服務訪問

- 🌐 **前端**: http://localhost:3000
- 📄 **後端 API**: http://localhost:8000/docs
- 🗄️ **PostgreSQL**: localhost:5432 (netorch/netorch)
- 🔴 **Redis**: localhost:6379

### 停止服務

```bash
# 停止所有服務
docker compose down

# 停止特定服務
docker compose stop <service-name>

# 停止並移除資料卷（⚠️ 這會刪除所有資料）
docker compose down -v
```

### 開發模式

開發環境使用熱重載：

```bash
# 使用開發配置啟動
docker compose -f docker-compose.dev.yml up -d
```

### 生產環境部署

```bash
# 生產環境部署
docker compose -f docker-compose.prod.yml up -d
```

## 🔐 必要設定：產生安全金鑰

**在執行 `docker compose up` 之前**，必須先產生兩把 key 並寫入
`backend/.env`。compose 檔案**刻意不留任何 fallback default** — 若任
一把 key 未設，服務會直接拒絕啟動並印出清楚錯誤訊息。這對一個會保管
網路裝置憑證的系統來說是最安全的預設行為。

### Step 1 — 從範本建立 env 檔

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

### Step 2 — 產生兩把 key

```bash
# SECRET_KEY — 用來簽 JWT session token
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(32))"

# ENCRYPTION_KEY — 加密儲存憑證用，必須是合法 Fernet key
# （44 字元 base64，結尾是 '='），不能自己亂填，否則解密會失敗。
python3 -c "from cryptography.fernet import Fernet; print('ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

### Step 3 — 寫入 `backend/.env`

打開 `backend/.env`，把輸出的兩行分別貼到空的
`SECRET_KEY=` 與 `ENCRYPTION_KEY=` 位置：

```env
# backend/.env （片段）
SECRET_KEY=<貼 token_urlsafe(32) 的輸出>
ENCRYPTION_KEY=<貼 Fernet.generate_key() 的輸出>
```

兩個值會透過 `docker-compose.yml` 的 `${SECRET_KEY:?...}` /
`${ENCRYPTION_KEY:?...}` 代入自動傳給 backend container。
**不需要**去改任何 `docker-compose*.yml`。

> ⚠️ **`backend/.env` 已在 `.gitignore` — 絕對不要 commit。**
>
> ⚠️ **`ENCRYPTION_KEY` 務必獨立備份**（例如密碼管理器、secret
> manager），不要只存在 repo。一旦遺失，已加密的憑證將無法解密。

## 🚀 首次啟動後的初始化

容器跑起來後，必須執行資料庫遷移並種入預設角色 / 權限 / admin：

```bash
# 1. 跑 migrations
docker compose exec backend alembic upgrade head

# 2. 種入 admin、權限、預設角色
docker compose exec backend python scripts/setup_test_user.py
docker compose exec backend python scripts/init_permissions.py
docker compose exec backend python scripts/init_default_roles.py
```

完成後用下面的預設帳號登入，**並立即到 Profile 頁面修改密碼**。

## 🤖 啟用 AI 功能（Optional）

AI Chat、AI Review、RAG 搜尋功能需要 Anthropic Claude 憑證。
**不設定 AI 也可以跑基礎功能**（裝置管理、RBAC、Ansible/Python 執行），
不需要 AI 的話可直接跳過這段。

### 方式 1：Anthropic 官方 API

1. 到 https://console.anthropic.com/ 申請 API key
2. 編輯 `backend/.env`：
   ```env
   ANTHROPIC_AUTH_TOKEN=sk-ant-...your-key...
   ANTHROPIC_MODEL=claude-opus-4-6-v1
   # ANTHROPIC_BASE_URL 保持空白即走官方端點
   ```

### 方式 2：自架 AWS Bedrock gateway

透過 `ANTHROPIC_BASE_URL` 指向你的 proxy：

```env
ANTHROPIC_AUTH_TOKEN=<your-gateway-token>
ANTHROPIC_BASE_URL=https://your-bedrock-proxy.example.com
ANTHROPIC_MODEL=us.anthropic.claude-opus-4-6-v1
```

### RAG / Embedding 模型

RAG 搜尋使用 local 的 **BGE-M3** 模型（約 2.3 GB），首次啟動 backend
會自動從 HuggingFace 下載，之後完全離線運作。如果你的網路環境不能
連 `huggingface.co`，請先手動下載：

```bash
pip install huggingface_hub
huggingface-cli download BAAI/bge-m3
```

設定完重啟 backend 與 celery：

```bash
docker compose restart backend celery-worker
```

完整可調參數（chunk 大小、vector search 門檻、AI review token 上限等）
請看 [`backend/.env.example`](backend/.env.example)。

## 📚 預設帳號

| 帳號  | 密碼     | 角色      |
| ----- | -------- | --------- |
| admin | admin123 | 管理員    |

> ⚠️ **首次登入後請立刻修改密碼**。預設帳號僅供初次開通使用。

## 📖 文件

- [QUICKSTART.md](QUICKSTART.md) - 詳細 setup 與疑難排解
- [CONTRIBUTING.md](CONTRIBUTING.md) - Bug 回報、Security 政策
- [COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md) - 商業授權條款


## 🔧 常用命令

```bash
# 啟動所有服務
docker compose up -d

# 停止所有服務
docker compose down

# 查看運行中的容器
docker ps

# 查看日誌
docker compose logs -f

# 重新建構並重啟
docker compose up -d --build

# 開發模式
docker compose -f docker-compose.dev.yml up -d

# 生產模式
docker compose -f docker-compose.prod.yml up -d
```

## 🤝 貢獻

本專案**目前不接受外部程式碼貢獻**（Pull Request）。這是為了保留提供商業
授權的能力，避免引入 Contributor License Agreement (CLA) 的複雜性。

歡迎透過以下方式參與：

- **Bug 回報**、**功能建議** → [GitHub Issues](https://github.com/cmlung/netorch-platform/issues)
- **使用情境與 Roadmap 討論** → GitHub Discussions
- **安全性回報** → 請私下 email 至 cmlung@gmail.com

詳細說明請參閱 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 📄 授權

NetOrch Platform 採用**雙授權模式**：

- **[AGPL v3](./LICENSE)** — 適用於開放原始碼使用。若您修改本軟體並透過
  網路提供服務（例如 SaaS），您必須依照 AGPL v3 的條款，向使用者提供完整
  對應的原始碼。
- **[Commercial License](./COMMERCIAL_LICENSE.md)** — 適用於閉源、專有
  產品，或內部企業系統使用。請聯絡
  [cmlung@gmail.com](mailto:cmlung@gmail.com) 洽詢商業授權。

Copyright (c) 2026 Lung Chiu-Ming (cmlung). All rights reserved.

## 📧 聯絡

- GitHub: https://github.com/cmlung/netorch-platform
- Issues: https://github.com/cmlung/netorch-platform/issues
- 商業授權洽詢: cmlung@gmail.com
