#!/usr/bin/env -S uv run python
"""
Windows 服務啟動腳本

完整的服務啟動和健康檢查腳本，專為 Windows 設計。
檢查前後端服務是否運行，如果沒有則啟動它們。

使用方式:
    uv run python scripts/start_services_win.py
    python scripts/start_services_win.py
"""

import os
import subprocess
import sys
import time
import json
from pathlib import Path
from typing import Optional


class Colors:
    """ANSI color codes for Windows Terminal"""
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'


def print_header(message: str):
    """Print header message"""
    print(f"\n{Colors.HEADER}{Colors.BOLD}{'='*70}")
    print(f"  {message}")
    print(f"{'='*70}{Colors.END}\n")


def print_step(message: str):
    """Print step message"""
    print(f"{Colors.CYAN}▶ {message}{Colors.END}")


def print_success(message: str):
    """Print success message"""
    print(f"{Colors.GREEN}✅ {message}{Colors.END}")


def print_error(message: str):
    """Print error message"""
    print(f"{Colors.RED}❌ {message}{Colors.END}", file=sys.stderr)


def print_warning(message: str):
    """Print warning message"""
    print(f"{Colors.YELLOW}⚠️  {message}{Colors.END}")


def print_info(message: str):
    """Print info message"""
    print(f"{Colors.BLUE}ℹ️  {message}{Colors.END}")


def check_port(port: int) -> bool:
    """Check if port is in use"""
    try:
        result = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True,
            text=True,
            timeout=5
        )
        # More precise check: look for LISTENING state
        for line in result.stdout.split('\n'):
            if f":{port}" in line and "LISTENING" in line:
                return True
        return False
    except Exception:
        return False


def get_process_on_port(port: int) -> Optional[int]:
    """Get PID of process using the port"""
    try:
        result = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True,
            text=True,
            timeout=5
        )
        for line in result.stdout.split('\n'):
            if f":{port}" in line and "LISTENING" in line:
                parts = line.split()
                if parts:
                    return int(parts[-1])
        return None
    except Exception:
        return None


def check_docker() -> bool:
    """Check if Docker Desktop is running"""
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=5
        )
        return result.returncode == 0
    except Exception:
        return False


def start_docker_desktop() -> bool:
    """Start Docker Desktop"""
    print_step("啟動 Docker Desktop...")
    
    # Try to find Docker Desktop executable
    docker_paths = [
        r"C:\Program Files\Docker\Docker\Docker Desktop.exe",
        r"C:\Program Files (x86)\Docker\Docker\Docker Desktop.exe",
    ]
    
    docker_exe = None
    for path in docker_paths:
        if Path(path).exists():
            docker_exe = path
            break
    
    if not docker_exe:
        print_error("找不到 Docker Desktop")
        print_info("請手動啟動 Docker Desktop")
        return False
    
    try:
        subprocess.Popen([docker_exe], shell=True)
        print_info("等待 Docker Desktop 啟動...")
        
        for i in range(60):
            time.sleep(2)
            if check_docker():
                print_success("Docker Desktop 已啟動")
                return True
            if i % 5 == 0 and i > 0:
                print(f"   等待中... ({i*2}s)")
        
        print_warning("Docker Desktop 啟動超時")
        return False
    except Exception as e:
        print_error(f"啟動 Docker Desktop 失敗: {e}")
        return False


def get_container_status() -> dict:
    """Get status of all netorch containers"""
    containers = {}
    try:
        result = subprocess.run(
            ["docker", "ps", "-a", "--filter", "name=netorch", "--format", "{{.Names}}\t{{.Status}}"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            for line in result.stdout.strip().split("\n"):
                if line:
                    parts = line.split("\t")
                    if len(parts) == 2:
                        name = parts[0]
                        status = parts[1]
                        is_running = status.startswith("Up")
                        containers[name] = {
                            "status": status,
                            "running": is_running
                        }
        return containers
    except Exception:
        return {}


def start_container(container_name: str) -> bool:
    """Start a Docker container"""
    try:
        print_step(f"啟動容器 {container_name}...")
        result = subprocess.run(
            ["docker", "start", container_name],
            capture_output=True,
            text=True,
            timeout=30
        )
        if result.returncode == 0:
            print_success(f"{container_name} 已啟動")
            return True
        else:
            print_error(f"啟動 {container_name} 失敗: {result.stderr}")
            return False
    except Exception as e:
        print_error(f"啟動 {container_name} 失敗: {e}")
        return False


def start_docker_services() -> bool:
    """Start all Docker services"""
    print_header("啟動 Docker 服務")
    
    # Check Docker
    if not check_docker():
        print_warning("Docker Desktop 未運行")
        if not start_docker_desktop():
            return False
    else:
        print_success("Docker Desktop 正在運行")
    
    # Get container status
    containers = get_container_status()
    
    if not containers:
        print_warning("找不到 netorch 容器")
        print_info("嘗試啟動容器...")
        try:
            subprocess.run(
                ["docker-compose", "up", "-d", "postgres", "redis"],
                timeout=60
            )
            time.sleep(5)
            containers = get_container_status()
        except Exception as e:
            print_error(f"啟動容器失敗: {e}")
            return False
    
    # Start containers
    required_services = ["postgres", "redis"]
    all_ok = True
    
    for service in required_services:
        container_name = f"netorch-{service}"
        if container_name in containers:
            if containers[container_name]["running"]:
                print_success(f"{service} 已在運行")
            else:
                if not start_container(container_name):
                    all_ok = False
        else:
            # Try alternative naming
            found = False
            for name in containers:
                if service in name.lower():
                    if containers[name]["running"]:
                        print_success(f"{service} 已在運行 ({name})")
                        found = True
                    else:
                        if start_container(name):
                            found = True
                        else:
                            all_ok = False
                    break
            if not found:
                print_warning(f"找不到 {service} 容器")
    
    if all_ok:
        print_success("所有 Docker 服務已啟動")
        time.sleep(3)  # Wait for services to be ready
    
    return all_ok


def check_backend_health() -> bool:
    """Check if backend is healthy"""
    try:
        import urllib.request
        response = urllib.request.urlopen("http://localhost:8000/docs", timeout=2)
        return response.status == 200
    except Exception:
        return False


def check_frontend_health() -> bool:
    """Check if frontend is healthy"""
    try:
        import urllib.request
        response = urllib.request.urlopen("http://localhost:3001", timeout=2)
        return response.status in [200, 307]
    except Exception:
        return False


def start_backend() -> Optional[subprocess.Popen]:
    """Start backend service"""
    print_step("啟動 Backend 服務...")
    
    backend_dir = Path(__file__).parent.parent / "backend"
    
    if not backend_dir.exists():
        print_error(f"Backend 目錄不存在: {backend_dir}")
        return None
    
    try:
        # Create a batch file to start backend with proper environment
        batch_content = f"""@echo off
cd /d "{backend_dir}"
echo Starting Backend...
uv run uvicorn app.main:app --reload --reload-dir app --host 0.0.0.0 --port 8000
pause
"""
        batch_file = backend_dir / "start_backend.bat"
        batch_file.write_text(batch_content, encoding="utf-8")
        
        # Start backend in new window using the batch file
        process = subprocess.Popen(
            ["start", "cmd", "/k", str(batch_file)],
            shell=True,
            cwd=str(backend_dir)
        )
        
        print_info("等待 Backend 啟動...")
        for i in range(30):
            time.sleep(1)
            if check_backend_health():
                print_success("Backend 已啟動")
                print_info("Backend API: http://localhost:8000")
                print_info("API Docs: http://localhost:8000/docs")
                return process
            if i % 5 == 0 and i > 0:
                print(f"   等待中... ({i}s)")
        
        print_warning("Backend 可能未完全就緒")
        return process
    except Exception as e:
        print_error(f"啟動 Backend 失敗: {e}")
        return None


def clean_next_cache(frontend_dir: Path) -> bool:
    """Clean .next cache directory with retry logic for Windows"""
    next_cache_dir = frontend_dir / ".next"
    
    if not next_cache_dir.exists():
        return True
    
    print_step("清理 .next 快取...")
    
    import shutil
    
    # 方法 1: 先嘗試終止可能佔用的 Node.js 程序
    try:
        result = subprocess.run(
            ["taskkill", "/F", "/IM", "node.exe"],
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode == 0:
            print_info("已終止 Node.js 程序")
            time.sleep(2)
    except Exception:
        pass  # 沒有 node.exe 運行也沒關係
    
    # 方法 2: 重試刪除
    max_retries = 3
    for attempt in range(max_retries):
        try:
            # 使用 on_error 處理無法刪除的檔案
            def handle_remove_error(func, path, exc_info):
                """Handle errors during rmtree"""
                import stat
                # 嘗試修改權限後重試
                try:
                    os.chmod(path, stat.S_IWRITE)
                    func(path)
                except Exception:
                    pass  # 忽略仍然失敗的檔案
            
            shutil.rmtree(next_cache_dir, onerror=handle_remove_error)
            print_success(".next 快取已清理")
            return True
        except Exception as e:
            if attempt < max_retries - 1:
                print_warning(f"清理失敗，重試中... ({attempt + 1}/{max_retries})")
                time.sleep(2)
            else:
                print_warning(f"清理 .next 快取失敗: {e}")
                print_info("將跳過快取清理，直接啟動（可能使用舊快取）")
    
    # 方法 3: 如果還是失敗，嘗試只刪除 cache 子目錄
    cache_dir = next_cache_dir / "cache"
    if cache_dir.exists():
        try:
            shutil.rmtree(cache_dir, ignore_errors=True)
            print_info("已清理部分快取")
        except Exception:
            pass
    
    return False


def start_frontend() -> Optional[subprocess.Popen]:
    """Start frontend service"""
    print_step("啟動 Frontend 服務...")
    
    frontend_dir = Path(__file__).parent.parent / "frontend"
    
    if not frontend_dir.exists():
        print_error(f"Frontend 目錄不存在: {frontend_dir}")
        return None
    
    # Clean .next cache before starting
    clean_next_cache(frontend_dir)
    
    try:
        # Create a batch file to start frontend with proper working directory
        batch_content = f"""@echo off
cd /d "{frontend_dir}"
echo Starting Frontend...
pnpm run dev -p 3001
pause
"""
        batch_file = frontend_dir / "start_frontend.bat"
        batch_file.write_text(batch_content, encoding="utf-8")
        
        # Start frontend in new window using the batch file
        process = subprocess.Popen(
            ["start", "cmd", "/k", str(batch_file)],
            shell=True,
            cwd=str(frontend_dir)
        )
        
        print_info("等待 Frontend 啟動...")
        for i in range(30):
            time.sleep(1)
            if check_frontend_health():
                print_success("Frontend 已啟動")
                print_info("Frontend: http://localhost:3001")
                return process
            if i % 5 == 0 and i > 0:
                print(f"   等待中... ({i}s)")
        
        print_warning("Frontend 可能未完全就緒")
        return process
    except Exception as e:
        print_error(f"啟動 Frontend 失敗: {e}")
        return None


def start_celery_wsl() -> bool:
    """Start Celery worker in WSL"""
    print_step("啟動 Celery Worker (WSL)...")
    
    backend_dir = Path(__file__).parent.parent / "backend"
    
    try:
        # Check if WSL is available
        result = subprocess.run(
            ["wsl", "--list", "--quiet"],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode != 0:
            print_error("WSL 未安裝或未啟用")
            print_info("請安裝 WSL: wsl --install")
            return False
        
        print_success("WSL 可用")
        
        # Convert Windows path to WSL path
        win_path = str(backend_dir).replace("\\", "/")
        if ":" in win_path:
            drive = win_path[0].lower()
            win_path = f"/mnt/{drive}{win_path[2:]}"
        
        print_info(f"WSL 路徑: {win_path}")
        
        # Get Windows host IP (WSL gateway) - use simpler command
        get_ip_cmd = "ip route | grep default | head -1 | cut -d' ' -f3"
        result = subprocess.run(
            ["wsl", "bash", "-c", get_ip_cmd],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode != 0 or not result.stdout.strip():
            print_error("無法取得 Windows 主機 IP")
            return False
        
        windows_host = result.stdout.strip()
        print_info(f"Windows 主機 IP: {windows_host}")
        print_info(f"WSL 將使用 localhost 連接（Windows 11 localhost forwarding）")
        
        # Check if virtual environment exists in WSL
        check_venv_cmd = f'cd "{win_path}" && test -d .venv-wsl && echo "exists"'
        result = subprocess.run(
            ["wsl", "bash", "-c", check_venv_cmd],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if "exists" not in result.stdout:
            print_warning("WSL 中的虛擬環境不存在，正在創建...")
            print_info("這可能需要幾分鐘...")
            create_venv_cmd = f'cd "{win_path}" && python3 -m venv .venv-wsl && source .venv-wsl/bin/activate && pip install -e .'
            subprocess.run(
                ["wsl", "bash", "-c", create_venv_cmd],
                timeout=300
            )
            print_success("虛擬環境已創建")
        
        # Kill existing Celery worker if running
        check_pid_cmd = f'cd "{win_path}" && test -f logs/celery_worker.pid && cat logs/celery_worker.pid'
        result = subprocess.run(
            ["wsl", "bash", "-c", check_pid_cmd],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0 and result.stdout.strip():
            old_pid = result.stdout.strip()
            print_info(f"停止現有的 Celery Worker (PID: {old_pid})...")
            kill_cmd = f'kill {old_pid} 2>/dev/null || true'
            subprocess.run(["wsl", "bash", "-c", kill_cmd], timeout=5)
            time.sleep(2)
        
        # Start Celery in WSL
        print_info("在 WSL 中啟動 Celery...")
        
        # Windows 11 WSL2 supports localhost forwarding, so we can use localhost
        start_script = f'''#!/bin/bash
set -e
cd "{win_path}" || exit 1
mkdir -p logs || exit 1
source .venv-wsl/bin/activate || exit 1
export PYTHONPATH="{win_path}"
celery -A app.core.celery_app worker --loglevel=info --pool=prefork --concurrency=4 --logfile=logs/celery_worker.log > /dev/null 2>&1 &
PID=$!
echo $PID > logs/celery_worker.pid || exit 1
sleep 1
if ps -p $PID > /dev/null 2>&1; then
    echo $PID
else
    echo "ERROR: Celery failed to start" >&2
    exit 1
fi
'''
        
        # Write script to temp file with Unix line endings
        script_path = backend_dir / "start_celery_temp.sh"
        script_path.write_text(start_script, encoding="utf-8", newline='\n')
        
        # Convert to WSL path
        script_wsl_path = f"{win_path}/start_celery_temp.sh"
        
        # Make executable and run
        subprocess.run(["wsl", "chmod", "+x", script_wsl_path], timeout=5)
        result = subprocess.run(
            ["wsl", "bash", script_wsl_path],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        # Clean up temp script
        script_path.unlink(missing_ok=True)
        
        if result.returncode == 0 and result.stdout.strip():
            pid = result.stdout.strip()
            print_info(f"Celery Worker PID: {pid}")
            time.sleep(3)
            
            # Verify process is running
            check_running = subprocess.run(
                ["wsl", "bash", "-c", f'ps -p {pid} > /dev/null 2>&1 && echo "running"'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if "running" in check_running.stdout:
                print_success("Celery Worker 已在 WSL 中啟動")
                print_info(f"即時監控: wsl tail -F \"{win_path}/logs/celery_worker.log\"")
                return True
            else:
                print_warning(f"Celery 啟動但進程未運行")
                # Check logs
                log_result = subprocess.run(
                    ["wsl", "bash", "-c", f'tail -20 "{win_path}/logs/celery_worker.log"'],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                if log_result.stdout:
                    print_error("最近的日誌:")
                    print(log_result.stdout)
                return False
        
        print_error("啟動 Celery Worker 失敗")
        if result.stderr:
            print_error(f"錯誤: {result.stderr}")
        return False
            
    except Exception as e:
        print_error(f"啟動 Celery Worker 失敗: {e}")
        import traceback
        traceback.print_exc()
        return False


def start_celery_beat_wsl() -> bool:
    """Start Celery beat scheduler in WSL"""
    print_step("啟動 Celery Beat (WSL)...")
    
    backend_dir = Path(__file__).parent.parent / "backend"
    
    try:
        # Convert Windows path to WSL path
        win_path = str(backend_dir).replace("\\", "/")
        if ":" in win_path:
            drive = win_path[0].lower()
            win_path = f"/mnt/{drive}{win_path[2:]}"
        
        # Kill existing Celery beat if running
        check_pid_cmd = f'cd "{win_path}" && test -f logs/celery_beat.pid && cat logs/celery_beat.pid'
        result = subprocess.run(
            ["wsl", "bash", "-c", check_pid_cmd],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0 and result.stdout.strip():
            old_pid = result.stdout.strip()
            print_info(f"停止現有的 Celery Beat (PID: {old_pid})...")
            kill_cmd = f'kill {old_pid} 2>/dev/null || true'
            subprocess.run(["wsl", "bash", "-c", kill_cmd], timeout=5)
            time.sleep(2)
        
        # Start Celery Beat in WSL
        print_info("在 WSL 中啟動 Celery Beat...")
        
        start_script = f'''#!/bin/bash
set -e
cd "{win_path}" || exit 1
mkdir -p logs || exit 1
source .venv-wsl/bin/activate || exit 1
export PYTHONPATH="{win_path}"
celery -A app.core.celery_app beat --loglevel=info --logfile=logs/celery_beat.log --pidfile=logs/celery_beat.pid --schedule=logs/celerybeat-schedule > /dev/null 2>&1 &
PID=$!
echo $PID > logs/celery_beat.pid || exit 1
sleep 1
if ps -p $PID > /dev/null 2>&1; then
    echo $PID
else
    echo "ERROR: Celery Beat failed to start" >&2
    exit 1
fi
'''
        
        # Write script to temp file
        script_path = backend_dir / "start_celery_beat_temp.sh"
        script_path.write_text(start_script, encoding="utf-8", newline='\n')
        
        # Convert to WSL path
        script_wsl_path = f"{win_path}/start_celery_beat_temp.sh"
        
        # Make executable and run
        subprocess.run(["wsl", "chmod", "+x", script_wsl_path], timeout=5)
        result = subprocess.run(
            ["wsl", "bash", script_wsl_path],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        # Clean up temp script
        script_path.unlink(missing_ok=True)
        
        if result.returncode == 0 and result.stdout.strip():
            pid = result.stdout.strip()
            print_info(f"Celery Beat PID: {pid}")
            time.sleep(2)
            
            # Verify process is running
            check_running = subprocess.run(
                ["wsl", "bash", "-c", f'ps -p {pid} > /dev/null 2>&1 && echo "running"'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if "running" in check_running.stdout:
                print_success("Celery Beat 已在 WSL 中啟動")
                print_info(f"即時監控: wsl tail -F \"{win_path}/logs/celery_beat.log\"")
                return True
            else:
                print_warning("Celery Beat 啟動但進程未運行")
                return False
        else:
            print_error(f"啟動 Celery Beat 失敗: {result.stderr}")
            return False
            
    except Exception as e:
        print_error(f"啟動 Celery Beat 時發生錯誤: {e}")
        return False


def start_celery_config_worker_wsl() -> bool:
    """Start dedicated Celery worker for config backup with high concurrency in WSL"""
    print_step("啟動 Celery Config Backup Worker (WSL)...")

    backend_dir = Path(__file__).parent.parent / "backend"

    try:
        # Convert Windows path to WSL path
        win_path = str(backend_dir).replace("\\", "/")
        if ":" in win_path:
            drive = win_path[0].lower()
            win_path = f"/mnt/{drive}{win_path[2:]}"

        # Kill existing config worker if running
        check_pid_cmd = f'cd "{win_path}" && test -f logs/celery_config_worker.pid && cat logs/celery_config_worker.pid'
        result = subprocess.run(
            ["wsl", "bash", "-c", check_pid_cmd],
            capture_output=True,
            text=True,
            timeout=5
        )

        if result.returncode == 0 and result.stdout.strip():
            old_pid = result.stdout.strip()
            print_info(f"停止現有的 Config Worker (PID: {old_pid})...")
            kill_cmd = f'kill {old_pid} 2>/dev/null || true'
            subprocess.run(["wsl", "bash", "-c", kill_cmd], timeout=5)
            time.sleep(2)

        # Start dedicated config backup worker with high concurrency
        print_info("在 WSL 中啟動 Config Backup Worker (concurrency=16)...")

        start_script = f'''#!/bin/bash
set -e
cd "{win_path}" || exit 1
mkdir -p logs || exit 1
source .venv-wsl/bin/activate || exit 1
export PYTHONPATH="{win_path}"
celery -A app.core.celery_app worker --loglevel=info --pool=prefork --concurrency=16 --queues=config_backup --hostname=config_worker@%h --logfile=logs/celery_config_worker.log > /dev/null 2>&1 &
PID=$!
echo $PID > logs/celery_config_worker.pid || exit 1
sleep 1
if ps -p $PID > /dev/null 2>&1; then
    echo $PID
else
    echo "ERROR: Config Worker failed to start" >&2
    exit 1
fi
'''

        # Write script to temp file
        script_path = backend_dir / "start_celery_config_temp.sh"
        script_path.write_text(start_script, encoding="utf-8", newline='\n')

        # Convert to WSL path
        script_wsl_path = f"{win_path}/start_celery_config_temp.sh"

        # Make executable and run
        subprocess.run(["wsl", "chmod", "+x", script_wsl_path], timeout=5)
        result = subprocess.run(
            ["wsl", "bash", script_wsl_path],
            capture_output=True,
            text=True,
            timeout=10
        )

        # Clean up temp script
        script_path.unlink(missing_ok=True)

        if result.returncode == 0 and result.stdout.strip():
            pid = result.stdout.strip()
            print_info(f"Config Worker PID: {pid}")
            time.sleep(2)

            # Verify process is running
            check_running = subprocess.run(
                ["wsl", "bash", "-c", f'ps -p {pid} > /dev/null 2>&1 && echo "running"'],
                capture_output=True,
                text=True,
                timeout=5
            )

            if "running" in check_running.stdout:
                print_success("Config Backup Worker 已在 WSL 中啟動 (16 concurrent)")
                print_info(f"即時監控: wsl tail -F \"{win_path}/logs/celery_config_worker.log\"")
                return True
            else:
                print_warning("Config Worker 啟動但進程未運行")
                return False
        else:
            print_error(f"啟動 Config Worker 失敗: {result.stderr}")
            return False

    except Exception as e:
        print_error(f"啟動 Config Worker 時發生錯誤: {e}")
        return False


def save_process_info(processes: dict):
    """Save process information"""
    pid_file = Path(__file__).parent.parent / ".netorch_pids_win.json"
    
    pids = {}
    for name, proc in processes.items():
        if proc:
            pids[name] = proc.pid
    
    if pids:
        with open(pid_file, "w") as f:
            json.dump(pids, f, indent=2)
        print_info(f"Process IDs 已儲存")


def main():
    """Main function"""
    print_header("NetOrch 服務啟動 (Windows)")
    
    # Start Docker services
    if not start_docker_services():
        print_error("Docker 服務啟動失敗")
        print_info("請確認 Docker Desktop 已安裝並正常運行")
        return 1
    
    # Check if services are already running
    print_header("檢查服務狀態")
    
    backend_running = check_port(8000)
    frontend_running = check_port(3001)
    
    if backend_running:
        print_info("Backend 已在運行 (port 8000)")
    if frontend_running:
        print_info("Frontend 已在運行 (port 3001)")
    
    # Start services
    print_header("啟動應用服務")
    
    processes = {}
    
    if not backend_running:
        backend_proc = start_backend()
        if backend_proc:
            processes['backend'] = backend_proc
    
    if not frontend_running:
        frontend_proc = start_frontend()
        if frontend_proc:
            processes['frontend'] = frontend_proc
    
    # Start Celery (WSL)
    celery_running = start_celery_wsl()

    # Start Celery Beat (WSL)
    celery_beat_running = start_celery_beat_wsl()

    # Start Config Backup Worker (WSL) - dedicated worker with high concurrency
    config_worker_running = start_celery_config_worker_wsl()

    # Save process info
    if processes:
        save_process_info(processes)

    # Convert backend path to WSL path for log viewing
    backend_dir = Path(__file__).parent.parent / "backend"
    wsl_backend_path = str(backend_dir).replace("\\", "/")
    if ":" in wsl_backend_path:
        drive = wsl_backend_path[0].lower()
        wsl_backend_path = f"/mnt/{drive}{wsl_backend_path[2:]}"

    # Summary
    print_header("啟動完成")
    print_success("所有服務已啟動")
    print()
    print_info("服務 URL:")
    print("  Backend:  http://localhost:8000")
    print("  Frontend: http://localhost:3001")
    print("  API Docs: http://localhost:8000/docs")
    print()
    print_info("服務狀態:")
    print(f"  Celery Worker:        {'✅ 運行中 (WSL, concurrency=4)' if celery_running else '❌ 未運行'}")
    print(f"  Celery Config Worker: {'✅ 運行中 (WSL, concurrency=16)' if config_worker_running else '❌ 未運行'}")
    print(f"  Celery Beat:          {'✅ 運行中 (WSL)' if celery_beat_running else '❌ 未運行'}")
    print()
    print_info("查看日誌:")
    print("  Backend:  查看 backend 視窗")
    print(f'  Celery Worker: wsl tail -F "{wsl_backend_path}/logs/celery_worker.log"')
    print(f'  Config Worker: wsl tail -F "{wsl_backend_path}/logs/celery_config_worker.log"')
    print(f'  Celery Beat:   wsl tail -F "{wsl_backend_path}/logs/celery_beat.log"')
    print("  Frontend: 查看 frontend 視窗")
    print()
    print_info("預設管理員帳號:")
    print("  Email: admin@netorch.local")
    print("  Password: admin123")
    print()
    print_warning("記得修改預設密碼！")
    print()
    print_info("停止服務: uv run python scripts/stop_services_win.py")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())