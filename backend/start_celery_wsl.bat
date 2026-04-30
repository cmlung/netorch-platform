@echo off
REM
REM 在 WSL 中啟動 Celery Worker
REM 這樣可以在 Windows 上運行 Ansible
REM

echo ==========================================
echo 🚀 在 WSL 中啟動 Celery Worker
echo ==========================================
echo.

REM 檢查 WSL 是否可用
wsl --list --quiet >nul 2>&1
if errorlevel 1 (
    echo ❌ WSL 未安裝或未啟用
    echo.
    echo 請安裝 WSL:
    echo   wsl --install
    echo.
    pause
    exit /b 1
)

echo ✅ WSL 可用
echo.

REM 取得當前目錄的 WSL 路徑
set "WIN_PATH=%~dp0"
set "WIN_PATH=%WIN_PATH:\=/%"
set "WIN_PATH=%WIN_PATH:C:=/mnt/c%"
set "WIN_PATH=%WIN_PATH:D:=/mnt/d%"
set "WIN_PATH=%WIN_PATH:E:=/mnt/e%"

echo 📂 Windows 路徑: %~dp0
echo 📂 WSL 路徑: %WIN_PATH%
echo.

echo 🔍 檢查 Python 環境...
wsl bash -c "cd '%WIN_PATH%' && python3 --version" >nul 2>&1
if errorlevel 1 (
    echo ❌ WSL 中未安裝 Python
    echo.
    echo 請在 WSL 中安裝 Python:
    echo   wsl sudo apt update
    echo   wsl sudo apt install python3 python3-pip python3-venv
    echo.
    pause
    exit /b 1
)

echo ✅ Python 已安裝
echo.

echo 🔍 檢查虛擬環境...
wsl bash -c "cd '%WIN_PATH%' && test -d .venv"
if errorlevel 1 (
    echo ⚠️  虛擬環境不存在，正在創建...
    wsl bash -c "cd '%WIN_PATH%' && python3 -m venv .venv"
    echo ✅ 虛擬環境已創建
    echo.
    
    echo 📦 安裝依賴...
    wsl bash -c "cd '%WIN_PATH%' && source .venv/bin/activate && pip install -e ."
    echo ✅ 依賴已安裝
    echo.
)

echo 🚀 啟動 Celery Worker...
echo.
echo 提示: 按 Ctrl+C 停止 Celery
echo.

REM 在 WSL 中啟動 Celery
wsl bash -c "cd '%WIN_PATH%' && source .venv/bin/activate && celery -A app.core.celery_app worker --loglevel=info --pool=prefork --concurrency=4 --logfile=logs/celery_worker.log"

pause
