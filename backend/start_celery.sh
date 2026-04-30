#!/bin/bash

# Start Celery Worker for NetOrch
# This script starts the Celery worker in the background

echo "Starting Celery worker..."

# Change to backend directory
cd "$(dirname "$0")"

# Start Celery worker with uv
# Note: Using prefork pool for parallel execution
# Concurrency: Number of worker processes (adjust based on CPU cores)
uv run celery -A app.core.celery_app worker \
    --loglevel=info \
    --concurrency=8 \
    --pool=prefork \
    --logfile=logs/celery_worker.log \
    --pidfile=logs/celery_worker.pid \
    --detach

if [ $? -eq 0 ]; then
    echo "✓ Celery worker started successfully"
    echo "  - Log file: logs/celery_worker.log"
    echo "  - PID file: logs/celery_worker.pid"
    echo ""
    echo "To stop the worker, run: ./stop_celery.sh"
else
    echo "✗ Failed to start Celery worker"
    exit 1
fi
