#!/bin/bash

# Check Celery Worker Status for NetOrch
# This script checks if the Celery worker is running

echo "Checking Celery worker status..."

# Change to backend directory
cd "$(dirname "$0")"

# Check if PID file exists
if [ ! -f logs/celery_worker.pid ]; then
    echo "✗ Celery worker is not running (no PID file found)"
    exit 1
fi

# Read PID from file
PID=$(cat logs/celery_worker.pid)

# Check if process is running
if ps -p $PID > /dev/null 2>&1; then
    echo "✓ Celery worker is running (PID: $PID)"
    echo ""
    echo "Process details:"
    ps -p $PID -o pid,ppid,user,%cpu,%mem,etime,command
    echo ""
    echo "Recent log entries:"
    tail -n 20 logs/celery_worker.log
    exit 0
else
    echo "✗ Celery worker is not running (PID $PID not found)"
    rm -f logs/celery_worker.pid
    exit 1
fi
