#!/bin/bash
set -e

# Get the directory of this script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Create logs directory
mkdir -p logs

# Activate virtual environment
source .venv-wsl/bin/activate

# Set PYTHONPATH
export PYTHONPATH="$SCRIPT_DIR"

# Start Celery in background
celery -A app.core.celery_app worker \
    --loglevel=info \
    --pool=prefork \
    --concurrency=4 \
    --logfile=logs/celery_worker.log \
    > /dev/null 2>&1 &

# Save PID
echo $! > logs/celery_worker.pid

# Output PID for verification
echo $!
