# Source this to point the backend at the local docker Postgres:  source scripts/dev-env.sh
# Reads the password from infra/.env (git-ignored); never echo these variables.
_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
_env="$_root/infra/.env"
# In a git worktree the env file lives in the main checkout.
[ -f "$_env" ] || _env="$(dirname "$(git -C "$_root" rev-parse --path-format=absolute --git-common-dir)")/infra/.env"
_pw="$(grep -E '^POSTGRES_PASSWORD=' "$_env" | cut -d= -f2-)"
export DATABASE_URL="postgresql+psycopg://sevasetu:${_pw}@127.0.0.1:5432/sevasetu"
export TEST_DATABASE_URL="postgresql+psycopg://sevasetu:${_pw}@127.0.0.1:5432/sevasetu_test"
# Stable token-signing key so a restarted API keeps accepting the browser's sign-in (git-ignored, never echoed).
_sec="$(grep -E '^SEVASETU_SECRET=' "$_env" | cut -d= -f2-)"
[ -n "$_sec" ] && export SEVASETU_SECRET="$_sec"
unset _sec
export SEVASETU_NOW="2026-12-09T10:00:00+05:30"
export LLM_MODE="${LLM_MODE:-replay}"
unset _pw _root _env
# Live AI (opt-in): SEVASETU_LLM=live source scripts/dev-env.sh
# Uses the local 9Router with the OpenCode Go provider (glm-5.3-flash follows our strict JSON schemas; deepseek-v4.1-flash returned wrong keys); mode "record" saves every call so the stage
# demo can replay it offline. Interim until the event's OpenAI credits are claimed.
if [ "${SEVASETU_LLM:-}" = "live" ]; then
  export LLM_BASE_URL="http://127.0.0.1:20128/v1"
  export LLM_API_KEY="${NINEROUTER_API_KEY:-}"
  export LLM_MODEL="${LLM_MODEL_OVERRIDE:-opencode-go/glm-5.3-flash}"
  export LLM_MODE="record"
fi
