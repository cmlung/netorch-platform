#!/usr/bin/env -S uv run python3
"""
服務啟動和健康檢查腳本

檢查前後端服務是否運行，如果沒有則啟動它們。
在啟動前會先檢查 Docker 和資料庫是否正常運行。

使用方式:
    uv run python start_services.py
    或
    ./start_services.py
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

# 配置
BACKEND_PORT = 8000
FRONTEND_PORT = 3001  # Frontend 本地運行使用 port 3001
BACKEND_DIR = Path(__file__).parent.parent / "backend"  # 從 scripts/ 往上一層
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"  # 從 scripts/ 往上一層
BACKEND_URL = f"http://localhost:{BACKEND_PORT}"
FRONTEND_URL = f"http://localhost:{FRONTEND_PORT}"
DB_HOST = "localhost"
DB_PORT = 5432
USE_LOCAL_FRONTEND = True  # 使用本地運行 Frontend 而不是容器
USE_LOCAL_BACKEND = True   # 使用本地運行 Backend 而不是容器


def check_port(port: int) -> bool:
    """檢查 port 是否有 server 在 LISTEN（排除 ESTABLISHED 連線的誤判）"""
    try:
        result = subprocess.run(
            ["lsof", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.returncode == 0 and bool(result.stdout.strip())
    except Exception as e:
        print(f"⚠️  檢查 port {port} 時發生錯誤: {e}")
        return False


def check_docker() -> bool:
    """檢查 Docker daemon 是否運行"""
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.returncode == 0
    except Exception:
        return False


def start_orbstack() -> bool:
    """啟動 OrbStack"""
    try:
        print("🚀 正在啟動 OrbStack...")
        result = subprocess.run(
            ["orbctl", "start"],
            capture_output=True,
            text=True,
            timeout=30,
        )

        if result.returncode == 0:
            # 等待 Docker daemon 完全啟動
            print("⏳ 等待 Docker daemon 啟動...")
            for i in range(30):
                time.sleep(1)
                if check_docker():
                    print("✅ OrbStack 已啟動")
                    return True
                if i % 5 == 0 and i > 0:
                    print(f"   等待中... ({i}s)")

            print("❌ Docker daemon 啟動超時")
            return False
        else:
            print(f"❌ 啟動 OrbStack 失敗: {result.stderr}")
            return False
    except FileNotFoundError:
        print("❌ 找不到 orbctl 命令")
        print("   請手動啟動 OrbStack 應用程式")
        return False
    except Exception as e:
        print(f"❌ 啟動 OrbStack 時發生錯誤: {e}")
        return False


def get_container_status() -> dict[str, dict]:
    """取得所有 netorch 相關容器的狀態"""
    containers = {}
    try:
        result = subprocess.run(
            [
                "docker", "ps", "-a", "--filter", "name=netorch-",
                "--format", "{{.Names}}\t{{.Status}}",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            for line in result.stdout.strip().split("\n"):
                if line:
                    parts = line.split("\t")
                    if len(parts) == 2:
                        name = parts[0].replace("netorch-", "")
                        status = parts[1]
                        is_running = status.startswith("Up")
                        containers[name] = {
                            "container_name": parts[0],
                            "status": status,
                            "running": is_running
                        }
        return containers
    except Exception:
        return {}


def start_container(container_name: str, service_name: str, wait_seconds: int = 5) -> bool:
    """啟動指定容器"""
    try:
        print(f"🚀 正在啟動 {service_name} 容器...")
        result = subprocess.run(
            ["docker", "start", container_name],
            capture_output=True,
            text=True,
            timeout=10,
        )

        if result.returncode == 0:
            print(f"⏳ 等待 {service_name} 啟動...")
            time.sleep(wait_seconds)
            print(f"✅ {service_name} 容器已啟動")
            return True
        else:
            print(f"❌ 啟動 {service_name} 容器失敗: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ 啟動 {service_name} 容器時發生錯誤: {e}")
        return False


def start_all_containers(skip_frontend: bool = True, skip_backend: bool = True) -> dict[str, bool]:
    """按順序啟動所有容器"""
    results = {}

    # 定義啟動順序和等待時間
    startup_order = [
        ("postgres", "PostgreSQL", 3),
        ("redis", "Redis", 2),
    ]

    # 如果不跳過 backend，則加入啟動列表
    if not skip_backend:
        startup_order.append(("backend", "Backend", 5))

    # 如果不跳過 frontend，則加入啟動列表
    if not skip_frontend:
        startup_order.append(("frontend", "Frontend", 5))

    containers = get_container_status()

    for service, display_name, wait_time in startup_order:
        if service not in containers:
            print(f"⚠️  找不到 {display_name} 容器 (netorch-{service})")
            results[service] = False
            continue

        container_info = containers[service]

        if container_info["running"]:
            print(f"✅ {display_name} 已在運行")
            results[service] = True
        else:
            results[service] = start_container(
                container_info["container_name"],
                display_name,
                wait_time
            )

    # 如果跳過 frontend 容器，確保它是停止的
    if skip_frontend and "frontend" in containers:
        container_info = containers["frontend"]
        if container_info["running"]:
            print("⚠️  停止 Frontend 容器（將使用本地運行）...")
            subprocess.run(
                ["docker", "stop", container_info["container_name"]],
                capture_output=True,
                timeout=10,
            )

    # 如果跳過 backend 容器，確保它是停止的
    if skip_backend and "backend" in containers:
        container_info = containers["backend"]
        if container_info["running"]:
            print("⚠️  停止 Backend 容器（將使用本地運行）...")
            subprocess.run(
                ["docker", "stop", container_info["container_name"]],
                capture_output=True,
                timeout=10,
            )

    return results


def check_database() -> bool:
    """檢查資料庫是否可連接（使用 pg_isready 應用層級檢查）"""
    try:
        result = subprocess.run(
            ["docker", "exec", "netorch-postgres", "pg_isready", "-U", "netorch"],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except Exception:
        return False


def check_redis() -> bool:
    """檢查 Redis 是否可連接（使用 redis-cli ping 應用層級檢查）"""
    try:
        result = subprocess.run(
            ["docker", "exec", "netorch-redis", "redis-cli", "ping"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.returncode == 0 and "PONG" in result.stdout
    except Exception:
        return False


def check_backend_health() -> bool:
    """檢查 backend 是否健康"""
    try:
        result = subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", f"{BACKEND_URL}/health"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip() == "200"
    except Exception:
        return False


def check_frontend_health() -> bool:
    """檢查 frontend 是否健康"""
    try:
        result = subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", FRONTEND_URL],
            capture_output=True,
            text=True,
            timeout=5,
        )
        # Frontend 可能返回 200 或 307 (redirect)
        status_code = result.stdout.strip()
        return status_code in ["200", "307"]
    except Exception:
        return False


def start_frontend():
    """啟動 frontend 服務（本地）"""
    print(f"🚀 啟動 Frontend (port {FRONTEND_PORT})...")

    if not FRONTEND_DIR.exists():
        print(f"❌ Frontend 目錄不存在: {FRONTEND_DIR}")
        return False

    try:
        # 使用 nohup 在背景啟動，指定 port
        log_file = FRONTEND_DIR / "frontend.log"
        fnm_path = shutil.which("fnm")

        if fnm_path:
            cmd = (
                f'cd {FRONTEND_DIR} && eval "$({fnm_path} env)" '
                f"&& nohup pnpm run dev -p {FRONTEND_PORT} > {log_file} 2>&1 &"
            )
        else:
            print("⚠️  未找到 fnm，改用目前 shell 環境啟動 pnpm")
            cmd = (
                f"cd {FRONTEND_DIR} "
                f"&& nohup pnpm run dev -p {FRONTEND_PORT} > {log_file} 2>&1 &"
            )

        subprocess.run(cmd, shell=True, check=True)

        # 等待服務啟動
        print("⏳ 等待 Frontend 啟動...")
        for i in range(30):
            time.sleep(1)
            if check_frontend_health():
                print(f"✅ Frontend 已啟動: {FRONTEND_URL}")
                print(f"📋 日誌檔案: {log_file}")
                return True
            if i % 5 == 0:
                print(f"   等待中... ({i}s)")

        print("❌ Frontend 啟動超時")
        print(f"   請檢查日誌: tail -f {log_file}")
        return False

    except Exception as e:
        print(f"❌ 啟動 Frontend 失敗: {e}")
        return False


def start_backend():
    """啟動 backend 服務"""
    print(f"🚀 啟動 Backend (port {BACKEND_PORT})...")

    if not BACKEND_DIR.exists():
        print(f"❌ Backend 目錄不存在: {BACKEND_DIR}")
        return False

    try:
        # 使用 nohup 在背景啟動
        log_file = BACKEND_DIR / "backend.log"
        cmd = (
            f"cd {BACKEND_DIR} && nohup uv run uvicorn app.main:app"
            f" --reload --reload-dir app"
            f" --host 0.0.0.0 --port {BACKEND_PORT}"
            f" > {log_file} 2>&1 &"
        )

        subprocess.run(cmd, shell=True, check=True)

        # 等待服務啟動
        print("⏳ 等待 Backend 啟動...")
        for i in range(30):
            time.sleep(1)
            if check_backend_health():
                print(f"✅ Backend 已啟動: {BACKEND_URL}")
                print(f"📄 API 文件: {BACKEND_URL}/docs")
                print(f"📋 日誌檔案: {log_file}")
                return True
            if i % 5 == 0:
                print(f"   等待中... ({i}s)")

        print("❌ Backend 啟動超時")
        print(f"   請檢查日誌: tail -f {log_file}")
        return False

    except Exception as e:
        print(f"❌ 啟動 Backend 失敗: {e}")
        return False


def _supervisorctl(subcmd: str, timeout: int = 5) -> subprocess.CompletedProcess:
    """執行 supervisorctl 子命令"""
    return subprocess.run(
        f"cd {BACKEND_DIR} && .venv/bin/supervisorctl -c supervisord.conf {subcmd}",
        shell=True, capture_output=True, text=True, timeout=timeout,
    )


def check_supervisord_running() -> bool:
    """檢查 supervisord 是否已在運行"""
    sock_file = BACKEND_DIR / "logs" / "supervisor.sock"
    if not sock_file.exists():
        return False
    try:
        return _supervisorctl("status").returncode == 0
    except Exception:
        return False


def start_celery_services():
    """使用 supervisord 啟動所有 Celery 服務（worker、config-worker、beat）"""
    print("🚀 啟動 Celery 服務（via supervisord）...")

    if not BACKEND_DIR.exists():
        print(f"❌ Backend 目錄不存在: {BACKEND_DIR}")
        return False

    # 確保 logs 目錄存在
    logs_dir = BACKEND_DIR / "logs"
    logs_dir.mkdir(exist_ok=True)

    conf_file = BACKEND_DIR / "supervisord.conf"
    if not conf_file.exists():
        print(f"❌ supervisord.conf 不存在: {conf_file}")
        return False

    # 檢查 supervisord 是否已在運行
    if check_supervisord_running():
        # 檢查各程式狀態，僅在需要時才啟動
        status_result = _supervisorctl("status")
        lines = [x for x in status_result.stdout.strip().split("\n") if x.strip()]
        all_running = lines and all("RUNNING" in line for line in lines)

        if all_running:
            print("✅ 所有 Celery 服務已在運行（由 supervisord 管理）")
            _print_supervisord_status()
            return True

        # 有程式未在 RUNNING 狀態，嘗試啟動它們
        print("   部分程式未在運行，啟動中...")
        for line in lines:
            if "RUNNING" not in line:
                program_name = line.split()[0]
                _supervisorctl(f"start {program_name}", timeout=15)

        # 等待確認啟動
        time.sleep(5)
        _print_supervisord_status()
        return check_supervisord_running()

    # 清理可能殘留的 socket/pid 檔案
    for stale_file in ["supervisor.sock", "supervisord.pid"]:
        stale_path = logs_dir / stale_file
        if stale_path.exists():
            stale_path.unlink()

    try:
        # 啟動 supervisord（daemon 模式）
        result = subprocess.run(
            f"cd {BACKEND_DIR} && .venv/bin/supervisord -c supervisord.conf",
            shell=True,
            capture_output=True,
            text=True,
            timeout=15,
        )

        if result.returncode != 0:
            print(f"❌ supervisord 啟動失敗: {result.stderr}")
            return False

        # 確認 supervisord 已接管所有程式（不需等 RUNNING，STARTING 也算正常）
        # supervisord 的 autorestart=true 會自行管理後續健康狀態
        ok_states = {"STARTING", "RUNNING"}
        for i in range(8):
            time.sleep(1)
            if check_supervisord_running():
                status_result = _supervisorctl("status")
                lines = [x for x in status_result.stdout.strip().split("\n") if x.strip()]
                if lines and all(
                    any(s in line for s in ok_states) for line in lines
                ):
                    print("✅ 所有 Celery 服務已啟動（由 supervisord 管理）")
                    _print_supervisord_status()
                    return True

        print("⚠️  Celery 服務可能未完全啟動")
        _print_supervisord_status()
        return False

    except Exception as e:
        print(f"❌ 啟動 Celery 服務失敗: {e}")
        return False


def _print_supervisord_status():
    """列印 supervisord 管理的所有程式狀態"""
    try:
        result = _supervisorctl("status")
        if result.stdout.strip():
            for line in result.stdout.strip().split("\n"):
                print(f"   {line}")
    except Exception:
        pass


def main():
    """主函數"""
    print("=" * 60)
    print("🔍 NetOrch 服務健康檢查")
    print("=" * 60)

    backend_running = False
    frontend_running = False

    # 檢查 Docker
    print("\n🐳 檢查 Docker daemon...")
    if not check_docker():
        print("❌ Docker daemon 未運行")
        print("   嘗試自動啟動 OrbStack...")

        if not start_orbstack():
            print("\n   無法自動啟動 OrbStack")
            print("   請手動啟動:")
            print("   1. 開啟 OrbStack 應用程式")
            print("   2. 或執行: orbctl start")
            return 1
    else:
        print("✅ Docker daemon 正在運行")

    # 啟動所有容器
    print("\n📦 啟動 Docker 容器...")
    print("=" * 60)

    container_results = start_all_containers(
        skip_frontend=USE_LOCAL_FRONTEND,
        skip_backend=USE_LOCAL_BACKEND,
    )

    # 檢查啟動結果
    all_containers_ok = all(container_results.values())

    if not all_containers_ok:
        print("\n⚠️  部分容器未能啟動")
        for service, success in container_results.items():
            if not success:
                print(f"   ❌ {service} 啟動失敗")
        print("\n   建議檢查:")
        print("   1. 容器狀態: docker ps -a")
        print("   2. 容器日誌: docker logs netorch-<service>")
        return 1

    print("\n✅ 所有容器已啟動")

    # 驗證服務健康狀態（應用層級檢查，取代 hardcoded sleep）
    print("\n🔍 驗證服務健康狀態...")

    # 檢查資料庫連接（pg_isready）
    print(f"   資料庫 ({DB_HOST}:{DB_PORT})...", end=" ")
    for _ in range(10):
        if check_database():
            print("✅")
            break
        time.sleep(1)
    else:
        print("❌")
        print("   提示: 檢查日誌 docker logs netorch-postgres")

    # 檢查 Redis 連接（redis-cli ping）
    print("   Redis (localhost:6379)...", end=" ")
    for _ in range(10):
        if check_redis():
            print("✅")
            break
        time.sleep(1)
    else:
        print("❌")
        print("   提示: 檢查日誌 docker logs netorch-redis")

    # 檢查 Backend
    print(f"   Backend ({BACKEND_URL})...", end=" ")

    # 如果使用本地 Backend，確保它已啟動
    if USE_LOCAL_BACKEND:
        if not check_backend_health():
            print("\n   啟動本地 Backend...")
            if start_backend():
                backend_running = True
            else:
                backend_running = False
        else:
            print("✅ (已在運行)")
            backend_running = True
    else:
        # 容器模式檢查
        for i in range(10):
            if check_backend_health():
                print("✅")
                backend_running = True
                break
            time.sleep(1)
        else:
            print("❌")
            print("   提示: 檢查日誌 docker logs netorch-backend")

    # 啟動 Celery 服務（worker + config-worker + beat，由 supervisord 統一管理）
    print("\n⚙️  啟動 Celery 服務...")
    celery_all_running = start_celery_services()

    # 啟動本地 Frontend
    if USE_LOCAL_FRONTEND:
        print(f"\n🌐 啟動本地 Frontend (port {FRONTEND_PORT})...")
        if check_port(FRONTEND_PORT):
            if check_frontend_health():
                print(f"✅ Frontend 已在運行: {FRONTEND_URL}")
                frontend_running = True
            else:
                print(f"⚠️  Port {FRONTEND_PORT} 被佔用但服務不健康")
                print("   建議手動檢查並重啟服務")
        else:
            frontend_running = start_frontend()

    # 總結
    print("\n" + "=" * 60)
    print("📊 服務狀態總結")
    print("=" * 60)
    ok, ng = "✅ 運行中", "❌ 未運行"
    pg = ok if container_results.get("postgres") else ng
    rd = ok if container_results.get("redis") else ng
    be = ok if backend_running else ng
    ce = ok if celery_all_running else ng
    fe = ok if frontend_running else ng
    be_mode = "本地" if USE_LOCAL_BACKEND else "容器"
    print(f"PostgreSQL:           {pg} (容器)")
    print(f"Redis:                {rd} (容器)")
    print(f"Backend:              {be} - {BACKEND_URL} ({be_mode})")
    print(f"Celery (supervisord): {ce} (worker×20 + config×20 + beat)")
    print(f"Frontend:             {fe} - {FRONTEND_URL} (本地)")

    if backend_running and frontend_running and celery_all_running:
        print("\n✅ 所有服務都已正常運行！")
        print(f"\n🌐 訪問應用: {FRONTEND_URL}")
        print(f"📄 API 文件: {BACKEND_URL}/docs")
        print("\n💡 提示:")
        print("   - 停止服務: uv run python scripts/stop_services_mac.py")
        print("   - 查看容器: docker ps")
        print(
            f"   - Celery 狀態: cd {BACKEND_DIR}"
            " && .venv/bin/supervisorctl -c supervisord.conf status"
        )
        if USE_LOCAL_BACKEND:
            print(f"   - Backend 日誌: tail -f {BACKEND_DIR}/backend.log")
        else:
            print("   - Backend 日誌: docker logs -f netorch-backend")
        log = BACKEND_DIR / "logs"
        print(f"   - Celery Worker 日誌: tail -f {log}/celery_worker.log")
        print(f"   - Celery Config 日誌: tail -f {log}/celery_config_worker.log")
        print(f"   - Celery Beat 日誌: tail -f {log}/celery_beat.log")
        if USE_LOCAL_FRONTEND:
            print(f"   - Frontend 日誌: tail -f {FRONTEND_DIR}/frontend.log")
        else:
            print("   - Frontend 日誌: docker logs -f netorch-frontend")
        return 0
    else:
        print("\n⚠️  部分服務未能啟動，請檢查日誌")
        return 1


if __name__ == "__main__":
    sys.exit(main())
