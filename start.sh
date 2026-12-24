
#!/usr/bin/env bash

set -Eeuo pipefail

echo "Starting Celery worker..."

uv run celery -A app.background_tasks.queueing:celery_app worker \
    --loglevel=info \
    --pool=solo \
    --concurrency=1 &

CELERY_PID=$!

echo "Starting FastAPI server..."

uv run uvicorn app.api:app \
    --host 0.0.0.0 \
    --port "${PORT:-10000}" &

API_PID=$!

shutdown() {
    echo "Stopping API and Celery..."

    kill -TERM "$API_PID" "$CELERY_PID" 2>/dev/null || true

    wait "$API_PID" 2>/dev/null || true
    wait "$CELERY_PID" 2>/dev/null || true
}

trap shutdown TERM INT

set +e
wait -n "$API_PID" "$CELERY_PID"
STATUS=$?
set -e

shutdown
exit "$STATUS"
