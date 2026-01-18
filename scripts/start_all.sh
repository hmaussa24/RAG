#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT_DIR/logs"

mkdir -p "$LOG_DIR"

echo "-> Levantando Qdrant..."
docker compose -f "$ROOT_DIR/docker-compose.yml" up -d

echo "-> Levantando backend..."
if pgrep -f "uvicorn app.main:app" >/dev/null; then
  echo "Backend ya esta corriendo."
else
  if [ -x "$ROOT_DIR/.venv/bin/python" ]; then
    PYTHON="$ROOT_DIR/.venv/bin/python"
  else
    PYTHON="python3"
  fi
  if [ ! -d "$ROOT_DIR/.venv" ]; then
    echo "-> Creando venv..."
    "$PYTHON" -m venv "$ROOT_DIR/.venv"
    PYTHON="$ROOT_DIR/.venv/bin/python"
  fi
  if [ -f "$ROOT_DIR/requirements.txt" ]; then
    echo "-> Instalando deps Python..."
    "$PYTHON" -m pip install -r "$ROOT_DIR/requirements.txt" >/dev/null
  fi
  (cd "$ROOT_DIR" && nohup "$PYTHON" -m uvicorn app.main:app --reload --port 8000 > "$LOG_DIR/backend.log" 2>&1 &)
  echo "Backend iniciado. Log: $LOG_DIR/backend.log"
fi

echo "-> Levantando frontend..."
if pgrep -f "vite" >/dev/null; then
  echo "Frontend ya esta corriendo."
else
  if [ ! -d "$ROOT_DIR/frontend/node_modules" ]; then
    echo "-> Instalando deps Frontend..."
    (cd "$ROOT_DIR/frontend" && npm install >/dev/null)
  fi
  (cd "$ROOT_DIR/frontend" && VITE_API_BASE_URL="http://127.0.0.1:8000" nohup npm run dev -- --host 127.0.0.1 --port 5173 > "$LOG_DIR/frontend.log" 2>&1 &)
  echo "Frontend iniciado. Log: $LOG_DIR/frontend.log"
fi

echo "Listo. UI: http://localhost:5173"

