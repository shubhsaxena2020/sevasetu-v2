#!/usr/bin/env bash
# Start the local stack for the demo: Postgres (docker), API on :8010, frontend on :5173.
# Port 8000 is taken by another app on the demo laptop, so the API uses 8010.
set -e
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
docker compose -f "$root/infra/docker-compose.yml" --env-file "$root/infra/.env" up -d db
source "$root/scripts/dev-env.sh"
(cd "$root/backend" && uv run uvicorn sevasetu.api.app:app --port 8010) &
(cd "$root/frontend" && npm run dev -- --port 5173 --strictPort)
