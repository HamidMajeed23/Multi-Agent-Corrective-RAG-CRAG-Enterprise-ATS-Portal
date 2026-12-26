#!/usr/bin/env bash
set -euo pipefail

mkdir -p /data/qdrant_storage /data/uploaded_documents

echo "[spaces] Starting FastAPI backend on :8000 ..."
cd /app
uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

# Wait for backend health
for i in $(seq 1 60); do
  if curl -sf http://127.0.0.1:8000/api/v1/health >/dev/null 2>&1; then
    echo "[spaces] Backend is healthy."
    break
  fi
  sleep 1
done

echo "[spaces] Starting Next.js frontend on :${PORT:-7860} ..."
cd /app/frontend
export PORT="${PORT:-7860}"
export HOSTNAME="0.0.0.0"
export BACKEND_INTERNAL_URL="http://127.0.0.1:8000"
node server.js &
FRONTEND_PID=$!

trap 'kill $BACKEND_PID $FRONTEND_PID 2>/dev/null || true' EXIT

wait -n $BACKEND_PID $FRONTEND_PID
