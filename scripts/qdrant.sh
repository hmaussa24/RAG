#!/usr/bin/env bash

set -euo pipefail

ACTION="${1:-up}"

case "$ACTION" in
  up)
    docker compose up -d
    ;;
  down)
    docker compose down
    ;;
  restart)
    docker compose down
    docker compose up -d
    ;;
  logs)
    docker compose logs -f --tail=200
    ;;
  *)
    echo "Uso: ./scripts/qdrant.sh [up|down|restart|logs]"
    exit 1
    ;;
esac

