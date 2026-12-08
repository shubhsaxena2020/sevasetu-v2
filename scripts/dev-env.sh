# Source this to point the backend at the local docker Postgres:  source scripts/dev-env.sh
# Reads the password from infra/.env (git-ignored); never echo these variables.
_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
_pw="$(grep -E '^POSTGRES_PASSWORD=' "$_root/infra/.env" | cut -d= -f2-)"
export DATABASE_URL="postgresql+psycopg://sevasetu:${_pw}@127.0.0.1:5432/sevasetu"
export TEST_DATABASE_URL="postgresql+psycopg://sevasetu:${_pw}@127.0.0.1:5432/sevasetu_test"
export SEVASETU_NOW="2026-12-09T10:00:00+05:30"
export LLM_MODE="${LLM_MODE:-replay}"
unset _pw _root
