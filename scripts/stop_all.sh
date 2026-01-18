#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "-> Deteniendo frontend..."
pkill -f "vite" || true

echo "-> Deteniendo backend..."
pkill -f "uvicorn app.main:app" || true

echo "-> Deteniendo Qdrant..."
docker compose -f "$ROOT_DIR/docker-compose.yml" down

echo "Listo."

