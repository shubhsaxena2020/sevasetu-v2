#!/usr/bin/env bash
# Rebuild a demo database from data/seed.dump, then apply the demo patch and the ledger history.
#   scripts/demo-reset.sh <dbname> [--force] [--skip-gate]
# Refuses the db named "sevasetu" unless --force is given. Never prints connection strings.
# data/seed.dump is git-ignored; set SEED_DUMP to use a copy outside this checkout.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

db="${1:-}"; force=""; skip_gate=""
shift || true
for a in "$@"; do
  case "$a" in --force) force=--force ;; --skip-gate) skip_gate=1 ;; *) echo "unknown flag $a" >&2; exit 2 ;; esac
done
[[ "$db" =~ ^[a-z][a-z0-9_]*$ ]] || { echo "usage: scripts/demo-reset.sh <dbname> [--force] [--skip-gate]" >&2; exit 2; }
if [[ "$db" == "sevasetu" && "$force" != "--force" ]]; then
  echo "refusing to reset the main database 'sevasetu' without --force" >&2; exit 2
fi

dump="${SEED_DUMP:-$root/data/seed.dump}"
if [[ ! -f "$dump" ]]; then
  # In a git worktree the dump lives in the main checkout.
  common="$(git -C "$root" rev-parse --path-format=absolute --git-common-dir)"
  dump="$(dirname "$common")/data/seed.dump"
fi
[[ -f "$dump" ]] || { echo "seed dump not found (set SEED_DUMP)" >&2; exit 1; }

pg() { docker compose -f "$root/infra/docker-compose.yml" exec -T db "$@"; }

echo "[1/8] database container"
pg pg_isready -U sevasetu -q

echo "[2/8] recreate database $db"
pg psql -U sevasetu -d postgres -q -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS \"$db\" WITH (FORCE)" -c "CREATE DATABASE \"$db\""

echo "[3/8] restore seed dump"
pg pg_restore -U sevasetu -d "$db" --no-owner --exit-on-error < "$dump"

source "$root/scripts/dev-env.sh"
export DATABASE_URL="${DATABASE_URL%/*}/$db"

echo "[4/8] migrate to head (the dump is at 0002)"
(cd "$root/backend" && uv run alembic upgrade head >/dev/null)

echo "[5/8] demo patch"
(cd "$root/backend" && uv run python -m sevasetu.seed.patch >/dev/null)

echo "[6/8] projects: v3 orgs, ~800 projects, demo beats"
(cd "$root/backend" && uv run python -m sevasetu.seed.projects)

echo "[7/8] ledger history"
(cd "$root/backend" && uv run python -m sevasetu.seed.ledger_history >/dev/null)

if [[ -z "$skip_gate" ]]; then
  echo "[8/8] gate room run (about a minute)"
  (cd "$root/backend" && uv run python -m sevasetu.seed.gate_run >/dev/null)
fi

# The eval dashboard reads a file, not the DB: make sure one stored run exists (a few seconds).
if [[ ! -f "$root/backend/eval_out/results.json" ]]; then
  echo "[+] eval dashboard: first stored run"
  (cd "$root/backend" && uv run python -m sevasetu.eval.run_all --out eval_out/ >/dev/null)
fi

echo "done: database $db is ready (start the API with DATABASE_URL pointing at it)"
