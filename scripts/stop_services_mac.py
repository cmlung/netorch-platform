#!/usr/bin/env -S uv run python3
"""
服務安全關閉腳本

安全地關閉所有 Docker 容器和本地運行的服務。

使用方式:
    uv run python stop_services.py
    或
    ./stop_services.py
"""
import subprocess
import sys
import time
from pathlib import Path

# 配置
BACKEND_PORT = 8000
FRONTEND_PORT = 3001  # Frontend 本地運行使用 port 3001
BACKEND_DIR = Path(__file__).parent.parent / "backend"  # 從 scripts/ 往上一層
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"  # 從 scripts/ 往上一層


def get_process_pid(port: int) -> list[str]:
    """取得在指定 port 上 LISTEN 的 process PID 列表（排除 ESTABLISHED 連線）"""
    try:
        result = subprocess.run(
            ["lsof", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip().split("\n")
        return []
    except Exception as e:
        print(f"⚠️  取得 port {port} 的 PID 時發生錯誤: {e}")
        return []


def get_process_info(pid: str) -> str:
    """取得 process 資訊"""
    try:
        result = subprocess.run(
            ["ps", "-p", pid, "-o", "comm="],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()
        return "Unknown"
    except Exception:
        return "Unknown"


def get_ppid(pid: str) -> str | None:
    """取得 process 的 parent PID"""
    try:
        result = subprocess.run(
            ["ps", "-o", "ppid=", "-p", pid],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
        return None
    except Exception:
        return None


def find_process_tree_root(pid: str) -> str:
    """從 leaf process 往上追溯到 nohup root process (PPID=1)"""
    visited = {pid}
    current = pid
    while True:
        ppid = get_ppid(current)
        if ppid is None or ppid in ("0", "1") or ppid in visited:
            return current
        visited.add(ppid)
        current = ppid


def get_descendants(pid: str) -> list[str]:
    """遞迴取得所有 descendant PIDs"""
    try:
        result = subprocess.run(
            ["pgrep", "-P", pid],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return []
        children = result.stdout.strip().split("\n")
        all_desc: list[str] = []
        for child in children:
            all_desc.append(child)
            all_desc.extend(get_descendants(child))
        return all_desc
    except Exception:
        return []


def _is_process_alive(pid: str) -> bool:
    """檢查 process 是否存活"""
    return subprocess.run(
        ["ps", "-p", pid], capture_output=True, timeout=5,
    ).returncode == 0


def stop_service(service_name: str, port: int) -> bool:
    """停止指定服務（包含完整 process tree）

    從 port listener 往上追溯到 nohup root process，
    再收集整棵 process tree 一次性殺掉，避免 parent 遺漏。
    """
    print(f"\n🛑 停止 {service_name} (port {port})...")

    pids = get_process_pid(port)

    if not pids:
        print(f"   ℹ️  {service_name} 未運行")
        return True

    # 從 port listener 往上追溯到 nohup root，收集完整 process tree
    roots = list(dict.fromkeys(find_process_tree_root(p) for p in pids))
    tree_pids: list[str] = []
    for root in roots:
        tree_pids.append(root)
        tree_pids.extend(get_descendants(root))
    tree_pids = list(dict.fromkeys(tree_pids))  # 去重

    print(f"   找到 process tree (root PID {', '.join(roots)})，共 {len(tree_pids)} 個 process:")
    for pid in tree_pids:
        name = get_process_info(pid)
        print(f"     PID {pid}: {name}")

    # 對所有 process 同時發送 SIGTERM
    print("   發送 SIGTERM 到整棵 process tree...")
    for pid in tree_pids:
        try:
            subprocess.run(["kill", "-15", pid], capture_output=True, timeout=5)
        except Exception:
            pass

    # 等待所有 process 結束（最多 5 秒）
    remaining = list(tree_pids)
    for _ in range(10):
        time.sleep(0.5)
        remaining = [p for p in remaining if _is_process_alive(p)]
        if not remaining:
            print(f"   ✅ {service_name} 已停止（所有 {len(tree_pids)} 個 process）")
            return True

    # SIGKILL 尚存活的 process
    print(f"   {len(remaining)} 個 process 未回應 SIGTERM，發送 SIGKILL...")
    for pid in remaining:
        try:
            subprocess.run(["kill", "-9", pid], capture_output=True, timeout=5)
        except Exception:
            pass

    time.sleep(0.5)
    still_alive = [p for p in remaining if _is_process_alive(p)]

    if not still_alive:
        print(f"   ✅ {service_name} 已強制停止")
        return True

    print(f"   ❌ 無法停止 {len(still_alive)} 個 process: {', '.join(still_alive)}")
    return False


def clean_log_files():
    """清理日誌檔案（可選）"""
    print("\n🧹 檢查日誌檔案...")

    backend_log = BACKEND_DIR / "backend.log"
    frontend_log = FRONTEND_DIR / "frontend.log"

    logs_found = False

    if backend_log.exists():
        size = backend_log.stat().st_size
        print(f"   Backend 日誌: {backend_log} ({size} bytes)")
        logs_found = True

    if frontend_log.exists():
        size = frontend_log.stat().st_size
        print(f"   Frontend 日誌: {frontend_log} ({size} bytes)")
        logs_found = True

    if logs_found:
        print("\n   提示: 如需清理日誌，可執行:")
        if backend_log.exists():
            print(f"   rm {backend_log}")
        if frontend_log.exists():
            print(f"   rm {frontend_log}")
    else:
        print("   ℹ️  沒有找到日誌檔案")


def get_running_containers() -> list[str]:
    """取得所有運行中的 netorch 容器"""
    try:
        result = subprocess.run(
            ["docker", "ps", "--filter", "name=netorch-", "--format", "{{.Names}}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip().split("\n")
        return []
    except Exception:
        return []


def stop_container(container_name: str) -> bool:
    """停止指定容器"""
    try:
        print(f"   停止容器 {container_name}...")
        result = subprocess.run(
            ["docker", "stop", container_name],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0:
            print(f"   ✅ {container_name} 已停止")
            return True
        else:
            print(f"   ❌ 停止 {container_name} 失敗: {result.stderr}")
            return False
    except Exception as e:
        print(f"   ❌ 停止 {container_name} 時發生錯誤: {e}")
        return False


def _supervisorctl(subcmd: str, timeout: int = 5) -> subprocess.CompletedProcess:
    """執行 supervisorctl 子命令"""
    return subprocess.run(
        f"cd {BACKEND_DIR} && .venv/bin/supervisorctl -c supervisord.conf {subcmd}",
        shell=True, capture_output=True, text=True, timeout=timeout,
    )


def _get_supervisord_pid(pid_file: Path) -> str | None:
    """從 pid 檔案讀取 supervisord 的 PID，並確認 process 存活"""
    if not pid_file.exists():
        return None
    try:
        pid = pid_file.read_text().strip()
        check = subprocess.run(["ps", "-p", pid], capture_output=True, timeout=5)
        return pid if check.returncode == 0 else None
    except (ValueError, FileNotFoundError, subprocess.TimeoutExpired):
        return None


def _force_kill_supervisord(pid: str) -> None:
    """SIGKILL supervisord 整棵 process tree"""
    # 收集所有子孫進程
    all_pids = [pid] + get_descendants(pid)
    # 先 SIGKILL 子進程，再殺 parent（避免 parent 重啟子進程）
    for p in reversed(all_pids):
        try:
            subprocess.run(["kill", "-9", p], capture_output=True, timeout=5)
        except Exception:
            pass


def _cleanup_supervisor_files(sock_file: Path, pid_file: Path) -> None:
    """清理 supervisord 殘留的 socket 和 pid 檔案"""
    for f in [sock_file, pid_file]:
        if f.exists():
            try:
                f.unlink()
            except OSError:
                pass


def stop_celery_services() -> bool:
    """使用 supervisorctl 停止所有 Celery 服務"""
    print("\n🛑 停止 Celery 服務（via supervisord）...")

    sock_file = BACKEND_DIR / "logs" / "supervisor.sock"
    pid_file = BACKEND_DIR / "logs" / "supervisord.pid"

    if not sock_file.exists():
        print("   ℹ️  supervisord 未運行（找不到 socket 檔案）")
        return True

    try:
        # 先顯示當前狀態
        status_result = _supervisorctl("status")
        if status_result.stdout.strip():
            print("   當前狀態:")
            for line in status_result.stdout.strip().split("\n"):
                print(f"     {line}")

        # 關閉 supervisord（會優雅地停止所有子程式）
        print("   發送 shutdown 指令...")
        _supervisorctl("shutdown", timeout=30)

        # Graceful 等待：30 秒內正常 shutdown 應足夠完成
        # 若 Celery worker 卡在 Redis 斷線重連等情況，不應無限等待
        graceful_wait = 30
        for i in range(graceful_wait):
            time.sleep(1)
            if not sock_file.exists() and not pid_file.exists():
                print("   ✅ 所有 Celery 服務已停止（supervisord 已關閉）")
                return True
            pid = _get_supervisord_pid(pid_file)
            if pid is None:
                _cleanup_supervisor_files(sock_file, pid_file)
                print("   ✅ 所有 Celery 服務已停止（supervisord 已關閉）")
                return True
            if i > 0 and i % 10 == 0:
                print(f"   ⏳ 等待 graceful shutdown 中... ({i}s)")

        # Graceful 超時 — 強制終止
        pid = _get_supervisord_pid(pid_file)
        if pid is None:
            _cleanup_supervisor_files(sock_file, pid_file)
            print("   ✅ 所有 Celery 服務已停止（supervisord 已關閉）")
            return True

        print(f"   ⚠️  Graceful shutdown 超時（{graceful_wait}s），強制終止 process tree...")
        _force_kill_supervisord(pid)
        time.sleep(1)

        # 確認已終止
        if _get_supervisord_pid(pid_file) is None:
            _cleanup_supervisor_files(sock_file, pid_file)
            print("   ✅ 所有 Celery 服務已強制停止")
            return True

        print("   ❌ 無法終止 supervisord，請手動處理")
        return False

    except Exception as e:
        print(f"   ❌ 停止 Celery 服務時發生錯誤: {e}")
        return False


def main():
    """主函數"""
    print("=" * 60)
    print("🛑 NetOrch 服務安全關閉")
    print("=" * 60)

    # 1. 先停止 Celery 服務（依賴 Redis/Postgres，必須先停）
    print("\n🔍 停止本地服務...")
    celery_stopped = stop_celery_services()
    backend_stopped = stop_service("Backend", BACKEND_PORT)
    frontend_stopped = stop_service("Frontend", FRONTEND_PORT)

    # 2. 最後停止 Docker 容器（Redis/Postgres 是其他服務的依賴）
    print("\n📦 停止 Docker 容器...")
    containers = get_running_containers()

    if containers:
        print(f"   找到 {len(containers)} 個運行中的容器")
        container_results = {}
        for container in containers:
            container_results[container] = stop_container(container)

        all_stopped = all(container_results.values())
    else:
        print("   ℹ️  沒有運行中的容器")
        all_stopped = True

    clean_log_files()

    # 總結
    print("\n" + "=" * 60)
    print("📊 關閉狀態總結")
    print("=" * 60)

    ok, ng = "✅ 已停止", "❌ 停止失敗"
    print("本地服務:")
    print(f"  Celery (supervisord): {ok if celery_stopped else ng}")
    print(f"  Backend:              {ok if backend_stopped else ng}")
    print(f"  Frontend:             {ok if frontend_stopped else ng}")

    if containers:
        print("\nDocker 容器:")
        for container in containers:
            status = "✅ 已停止" if container_results.get(container, False) else "❌ 停止失敗"
            print(f"  {container}: {status}")

    if all_stopped and backend_stopped and celery_stopped and frontend_stopped:
        print("\n✅ 所有服務已安全關閉")
        return 0
    else:
        print("\n⚠️  部分服務未能正常關閉")
        print("   建議手動檢查並處理")
        return 1


if __name__ == "__main__":
    sys.exit(main())
