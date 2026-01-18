#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_FILE="$ROOT_DIR/logs/backend.log"

if [ ! -f "$LOG_FILE" ]; then
  echo "No existe $LOG_FILE"
  exit 1
fi

tail -f "$LOG_FILE"

