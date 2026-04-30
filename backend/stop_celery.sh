#!/bin/bash

# Stop Celery Worker for NetOrch
# This script stops the Celery worker gracefully

echo "Stopping Celery worker..."

# Change to backend directory
cd "$(dirname "$0")"

# Check if PID file exists
if [ ! -f logs/celery_worker.pid ]; then
    echo "✗ Celery worker PID file not found"
    echo "  Worker may not be running or was started differently"
    exit 1
fi

# Read PID from file
PID=$(cat logs/celery_worker.pid)

# Check if process is running
if ! ps -p $PID > /dev/null 2>&1; then
    echo "✗ Celery worker (PID: $PID) is not running"
    rm -f logs/celery_worker.pid
    exit 1
fi

# Send TERM signal to gracefully shutdown
kill -TERM $PID

# Wait for process to stop (max 30 seconds)
echo "Waiting for worker to stop..."
for i in {1..30}; do
    if ! ps -p $PID > /dev/null 2>&1; then
        echo "✓ Celery worker stopped successfully"
        rm -f logs/celery_worker.pid
        exit 0
    fi
    sleep 1
done

# If still running, force kill
echo "Worker did not stop gracefully, forcing shutdown..."
kill -KILL $PID
rm -f logs/celery_worker.pid
echo "✓ Celery worker force stopped"
