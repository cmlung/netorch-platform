#!/usr/bin/env -S uv run python
"""
Windows 服務停止腳本

完整的服務停止腳本，專為 Windows 設計。
停止所有運行中的 NetOrch 服務和 Docker 容器。

使用方式:
    uv run python scripts/stop_services_win.py
    python scripts/stop_services_win.py
"""

import json
import subprocess
import sys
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


def stop_process(pid: int, name: str) -> bool:
    """Stop a process by PID"""
    try:
        print_step(f"停止 {name} (PID: {pid})...")
        
        # Try graceful shutdown first
        result = subprocess.run(
            ["taskkill", "/PID", str(pid)],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode == 0:
            print_success(f"{name} 已停止")
            return True
        
        # If graceful shutdown failed, force kill
        print_warning(f"{name} 未回應，強制停止...")
        result = subprocess.run(
            ["taskkill", "/F", "/PID", str(pid)],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode == 0:
            print_success(f"{name} 已強制停止")
            return True
        else:
            print_error(f"停止 {name} 失敗: {result.stderr}")
            return False
            
    except Exception as e:
        print_error(f"停止 {name} 失敗: {e}")
        return False


def stop_port_service(port: int, service_name: str) -> bool:
    """Stop service running on specific port"""
    pid = get_process_on_port(port)
    if pid:
        return stop_process(pid, service_name)
    else:
        print_info(f"{service_name} 未運行 (port {port})")
        return True


def get_container_status() -> dict:
    """Get status of all netorch containers"""
    containers = {}
    try:
        result = subprocess.run(
            ["docker", "ps", "--filter", "name=netorch", "--format", "{{.Names}}\t{{.Status}}"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            for line in result.stdout.strip().split("\n"):
                if line:
                    parts = line.split("\t")
                    if len(parts) == 2:
                        containers[parts[0]] = parts[1]
        return containers
    except Exception:
        return {}


def stop_container(container_name: str) -> bool:
    """Stop a Docker container"""
    try:
        print_step(f"停止容器 {container_name}...")
        result = subprocess.run(
            ["docker", "stop", container_name],
            capture_output=True,
            text=True,
            timeout=30
        )
        if result.returncode == 0:
            print_success(f"{container_name} 已停止")
            return True
        else:
            print_error(f"停止 {container_name} 失敗: {result.stderr}")
            return False
    except Exception as e:
        print_error(f"停止 {container_name} 失敗: {e}")
        return False


def stop_docker_services() -> bool:
    """Stop all Docker services"""
    print_header("停止 Docker 容器")
    
    containers = get_container_status()
    
    if not containers:
        print_info("沒有運行中的容器")
        return True
    
    print_info(f"找到 {len(containers)} 個運行中的容器")
    
    all_ok = True
    for container_name in containers:
        if not stop_container(container_name):
            all_ok = False
    
    return all_ok


def stop_celery_wsl() -> bool:
    """Stop Celery worker in WSL"""
    print_step("停止 Celery Worker (WSL)...")
    
    backend_dir = Path(__file__).parent.parent / "backend"
    
    try:
        # Convert Windows path to WSL path
        win_path = str(backend_dir).replace("\\", "/")
        if ":" in win_path:
            drive = win_path[0].lower()
            win_path = f"/mnt/{drive}{win_path[2:]}"
        
        # Check if PID file exists
        check_pid_cmd = f'cd "{win_path}" && test -f logs/celery_worker.pid && cat logs/celery_worker.pid'
        result = subprocess.run(
            ["wsl", "bash", "-c", check_pid_cmd],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode != 0 or not result.stdout.strip():
            print_info("Celery Worker 未運行（找不到 PID 檔案）")
            
            # Still try to kill any celery processes
            print_info("檢查是否有殘留的 Celery 進程...")
            kill_all_cmd = f'pkill -f "celery.*worker" 2>/dev/null || true'
            subprocess.run(
                ["wsl", "bash", "-c", kill_all_cmd],
                timeout=5
            )
        else:
            pid = result.stdout.strip()
            print_info(f"找到 Celery Worker PID: {pid}")
            
            # Try graceful shutdown first (SIGTERM)
            kill_cmd = f'kill {pid} 2>/dev/null && sleep 2 || true'
            subprocess.run(
                ["wsl", "bash", "-c", kill_cmd],
                timeout=10
            )
            
            # Check if still running
            check_running = subprocess.run(
                ["wsl", "bash", "-c", f'ps -p {pid} > /dev/null 2>&1 && echo "running"'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if "running" in check_running.stdout:
                print_warning("Celery Worker 未回應，強制停止...")
                # Force kill (SIGKILL)
                force_kill_cmd = f'kill -9 {pid} 2>/dev/null || true'
                subprocess.run(
                    ["wsl", "bash", "-c", force_kill_cmd],
                    timeout=5
                )
            
            # Also kill any child processes
            kill_children_cmd = f'pkill -P {pid} 2>/dev/null || true'
            subprocess.run(
                ["wsl", "bash", "-c", kill_children_cmd],
                timeout=5
            )
            
            # Remove PID file
            rm_cmd = f'cd "{win_path}" && rm -f logs/celery_worker.pid'
            subprocess.run(
                ["wsl", "bash", "-c", rm_cmd],
                timeout=5
            )
        
        print_success("Celery Worker 已停止")
        return True
        
    except Exception as e:
        print_warning(f"停止 Celery Worker 時發生錯誤: {e}")
        return False


def stop_celery_config_worker_wsl() -> bool:
    """Stop Celery config worker in WSL"""
    print_step("停止 Celery Config Worker (WSL)...")

    backend_dir = Path(__file__).parent.parent / "backend"

    try:
        # Convert Windows path to WSL path
        win_path = str(backend_dir).replace("\\", "/")
        if ":" in win_path:
            drive = win_path[0].lower()
            win_path = f"/mnt/{drive}{win_path[2:]}"

        # Check if PID file exists
        check_pid_cmd = f'cd "{win_path}" && test -f logs/celery_config_worker.pid && cat logs/celery_config_worker.pid'
        result = subprocess.run(
            ["wsl", "bash", "-c", check_pid_cmd],
            capture_output=True,
            text=True,
            timeout=5
        )

        if result.returncode != 0 or not result.stdout.strip():
            print_info("Celery Config Worker 未運行（找不到 PID 檔案）")

            # Still try to kill any celery config worker processes
            print_info("檢查是否有殘留的 Celery Config Worker 進程...")
            kill_all_cmd = f'pkill -f "celery.*config_backup" 2>/dev/null || true'
            subprocess.run(
                ["wsl", "bash", "-c", kill_all_cmd],
                timeout=5
            )
        else:
            pid = result.stdout.strip()
            print_info(f"找到 Celery Config Worker PID: {pid}")

            # Try graceful shutdown first (SIGTERM)
            kill_cmd = f'kill {pid} 2>/dev/null && sleep 2 || true'
            subprocess.run(
                ["wsl", "bash", "-c", kill_cmd],
                timeout=10
            )

            # Check if still running
            check_running = subprocess.run(
                ["wsl", "bash", "-c", f'ps -p {pid} > /dev/null 2>&1 && echo "running"'],
                capture_output=True,
                text=True,
                timeout=5
            )

            if "running" in check_running.stdout:
                print_warning("Celery Config Worker 未回應，強制停止...")
                # Force kill (SIGKILL)
                force_kill_cmd = f'kill -9 {pid} 2>/dev/null || true'
                subprocess.run(
                    ["wsl", "bash", "-c", force_kill_cmd],
                    timeout=5
                )

            # Also kill any child processes
            kill_children_cmd = f'pkill -P {pid} 2>/dev/null || true'
            subprocess.run(
                ["wsl", "bash", "-c", kill_children_cmd],
                timeout=5
            )

            # Remove PID file
            rm_cmd = f'cd "{win_path}" && rm -f logs/celery_config_worker.pid'
            subprocess.run(
                ["wsl", "bash", "-c", rm_cmd],
                timeout=5
            )

        print_success("Celery Config Worker 已停止")
        return True

    except Exception as e:
        print_warning(f"停止 Celery Config Worker 時發生錯誤: {e}")
        return False


def stop_celery_beat_wsl() -> bool:
    """Stop Celery beat in WSL"""
    print_step("停止 Celery Beat (WSL)...")
    
    backend_dir = Path(__file__).parent.parent / "backend"
    
    try:
        # Convert Windows path to WSL path
        win_path = str(backend_dir).replace("\\", "/")
        if ":" in win_path:
            drive = win_path[0].lower()
            win_path = f"/mnt/{drive}{win_path[2:]}"
        
        # Check if PID file exists
        check_pid_cmd = f'cd "{win_path}" && test -f logs/celery_beat.pid && cat logs/celery_beat.pid'
        result = subprocess.run(
            ["wsl", "bash", "-c", check_pid_cmd],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode != 0 or not result.stdout.strip():
            print_info("Celery Beat 未運行（找不到 PID 檔案）")
            
            # Still try to kill any celery beat processes
            print_info("檢查是否有殘留的 Celery Beat 進程...")
            kill_all_cmd = f'pkill -f "celery.*beat" 2>/dev/null || true'
            subprocess.run(
                ["wsl", "bash", "-c", kill_all_cmd],
                timeout=5
            )
        else:
            pid = result.stdout.strip()
            print_info(f"找到 Celery Beat PID: {pid}")
            
            # Try graceful shutdown first (SIGTERM)
            kill_cmd = f'kill {pid} 2>/dev/null && sleep 2 || true'
            subprocess.run(
                ["wsl", "bash", "-c", kill_cmd],
                timeout=10
            )
            
            # Check if still running
            check_running = subprocess.run(
                ["wsl", "bash", "-c", f'ps -p {pid} > /dev/null 2>&1 && echo "running"'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if "running" in check_running.stdout:
                print_warning("Celery Beat 未回應，強制停止...")
                # Force kill (SIGKILL)
                force_kill_cmd = f'kill -9 {pid} 2>/dev/null || true'
                subprocess.run(
                    ["wsl", "bash", "-c", force_kill_cmd],
                    timeout=5
                )
            
            # Remove PID file
            rm_cmd = f'cd "{win_path}" && rm -f logs/celery_beat.pid'
            subprocess.run(
                ["wsl", "bash", "-c", rm_cmd],
                timeout=5
            )
        
        print_success("Celery Beat 已停止")
        return True
        
    except Exception as e:
        print_warning(f"停止 Celery Worker 時發生錯誤: {e}")
        return False


def stop_application_services() -> bool:
    """Stop application services"""
    print_header("停止應用服務")
    
    # Try to stop from PID file first
    pid_file = Path(__file__).parent.parent / ".netorch_pids_win.json"
    
    if pid_file.exists():
        try:
            with open(pid_file, "r") as f:
                pids = json.load(f)
            
            if pids:
                print_info(f"從 PID 檔案找到 {len(pids)} 個服務")
                for name, pid in pids.items():
                    stop_process(pid, name)
                
                pid_file.unlink()
                print_success("PID 檔案已清理")
        except Exception as e:
            print_warning(f"讀取 PID 檔案失敗: {e}")
    
    # Also check ports
    print_step("檢查服務 ports...")
    backend_ok = stop_port_service(8000, "Backend")
    frontend_ok = stop_port_service(3001, "Frontend")
    
    return backend_ok and frontend_ok


def clean_log_files():
    """Clean log files"""
    print_header("清理日誌檔案")
    
    backend_dir = Path(__file__).parent.parent / "backend"
    frontend_dir = Path(__file__).parent.parent / "frontend"
    
    backend_log = backend_dir / "backend.log"
    frontend_log = frontend_dir / "frontend.log"
    
    logs_found = False
    
    if backend_log.exists():
        size = backend_log.stat().st_size / 1024
        print_info(f"Backend 日誌: {size:.1f} KB")
        logs_found = True
    
    if frontend_log.exists():
        size = frontend_log.stat().st_size / 1024
        print_info(f"Frontend 日誌: {size:.1f} KB")
        logs_found = True
    
    if not logs_found:
        print_info("沒有找到日誌檔案")


def main():
    """Main function"""
    print_header("NetOrch 服務停止 (Windows)")
    
    # Stop application services
    app_ok = stop_application_services()
    
    # Stop Celery (WSL)
    celery_ok = stop_celery_wsl()

    # Stop Celery Config Worker (WSL)
    celery_config_ok = stop_celery_config_worker_wsl()

    # Stop Celery Beat (WSL)
    celery_beat_ok = stop_celery_beat_wsl()
    
    # Stop Docker services
    docker_ok = stop_docker_services()
    
    # Clean logs
    clean_log_files()
    
    # Summary
    print_header("停止完成")
    
    if app_ok and celery_ok and celery_config_ok and celery_beat_ok and docker_ok:
        print_success("所有服務已停止")
        print()
        print_info("服務已停止:")
        print("  ✅ Backend")
        print("  ✅ Celery Worker (WSL)")
        print("  ✅ Celery Config Worker (WSL)")
        print("  ✅ Celery Beat (WSL)")
        print("  ✅ Frontend")
        print("  ✅ Docker 容器")
        print()
        print_info("重新啟動服務: uv run python scripts/start_services_win.py")
        return 0
    else:
        print_warning("部分服務未能正常停止")
        print()
        print_info("建議檢查:")
        print("  1. 工作管理員中的 process")
        print("  2. Docker Desktop 狀態")
        print("  3. 使用 netstat -ano 檢查 ports")
        return 1


if __name__ == "__main__":
    sys.exit(main())
