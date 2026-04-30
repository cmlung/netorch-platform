#!/usr/bin/env -S uv run python3
"""
服務重啟腳本

安全地重啟所有 Docker 容器和本地運行的服務。
先停止所有服務，然後重新啟動它們。

使用方式:
    uv run python scripts/restart_services_mac.py
    或
    ./scripts/restart_services_mac.py
"""
import subprocess
import sys
import time
from pathlib import Path

# 配置
SCRIPT_DIR = Path(__file__).parent
STOP_SCRIPT = SCRIPT_DIR / "stop_services_mac.py"
START_SCRIPT = SCRIPT_DIR / "start_services_mac.py"


def print_separator(char="=", length=60):
    """列印分隔線"""
    print(char * length)


def run_script(script_path: Path, script_name: str) -> bool:
    """執行指定的腳本"""
    print_separator()
    print(f"🔄 執行 {script_name}...")
    print_separator()
    print()
    
    try:
        result = subprocess.run(
            ["uv", "run", "python", str(script_path)],
            check=False,
        )
        
        print()
        if result.returncode == 0:
            print(f"✅ {script_name} 執行成功")
            return True
        else:
            print(f"❌ {script_name} 執行失敗 (exit code: {result.returncode})")
            return False
            
    except Exception as e:
        print(f"❌ 執行 {script_name} 時發生錯誤: {e}")
        return False


def main():
    """主函數"""
    print_separator()
    print("🔄 NetOrch 服務重啟")
    print_separator()
    print()
    
    # 檢查腳本是否存在
    if not STOP_SCRIPT.exists():
        print(f"❌ 找不到停止腳本: {STOP_SCRIPT}")
        return 1
    
    if not START_SCRIPT.exists():
        print(f"❌ 找不到啟動腳本: {START_SCRIPT}")
        return 1
    
    # 步驟 1: 停止所有服務
    print("📍 步驟 1/3: 停止所有服務")
    print()
    
    stop_success = run_script(STOP_SCRIPT, "stop_services_mac.py")
    
    if not stop_success:
        print()
        print("⚠️  停止服務時發生問題")
        print("   是否繼續啟動服務？ (y/n): ", end="")
        
        try:
            response = input().strip().lower()
            if response != "y":
                print("❌ 重啟已取消")
                return 1
        except KeyboardInterrupt:
            print("\n❌ 重啟已取消")
            return 1
    
    # 步驟 2: 等待一下確保所有服務完全停止
    print()
    print("📍 步驟 2/3: 等待服務完全停止...")
    wait_time = 3
    for i in range(wait_time, 0, -1):
        print(f"   等待 {i} 秒...", end="\r")
        time.sleep(1)
    print("   ✅ 等待完成" + " " * 20)
    
    # 步驟 3: 啟動所有服務
    print()
    print("📍 步驟 3/3: 啟動所有服務")
    print()
    
    start_success = run_script(START_SCRIPT, "start_services_mac.py")
    
    # 總結
    print()
    print_separator()
    print("📊 重啟結果總結")
    print_separator()
    
    if stop_success and start_success:
        print("✅ 所有服務已成功重啟")
        print()
        print("💡 提示:")
        print("   - 訪問應用: http://localhost:3001")
        print("   - API 文件: http://localhost:8000/docs")
        return 0
    elif start_success:
        print("⚠️  停止階段有問題，但啟動成功")
        print("   服務應該已正常運行")
        return 0
    else:
        print("❌ 重啟失敗")
        print()
        print("建議:")
        print("   1. 檢查錯誤訊息")
        print("   2. 手動執行停止腳本: uv run python scripts/stop_services_mac.py")
        print("   3. 手動執行啟動腳本: uv run python scripts/start_services_mac.py")
        return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\n❌ 重啟已被使用者中斷")
        sys.exit(1)
