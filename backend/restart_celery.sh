#!/bin/bash

# Restart Celery Worker for NetOrch
# This script stops and starts the Celery worker

echo "Restarting Celery worker..."

# Change to backend directory
cd "$(dirname "$0")"

# Stop worker if running
if [ -f logs/celery_worker.pid ]; then
    ./stop_celery.sh
    sleep 2
fi

# Start worker
./start_celery.sh
