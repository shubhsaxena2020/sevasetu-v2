# SevaSetu v2 (working title)

Agent-first opportunity marketplace for young people aged 15+: volunteering, hackathons,
competitions, learning, freelance work, internships and jobs, built on verified experience.

Plan: `../ai-kaushal-research/sevasetu-v2/PLAN.md` (kept outside this repo).

## Layout
- `backend/` Python 3.13, FastAPI (coming), Pydantic contracts in `src/sevasetu/domain/`
- `infra/` docker compose: Postgres 16 + pgvector, Jaeger
- `frontend/` Vite + React (coming)

## Run the tests
```
cd backend
uv sync
uv run pytest -q
```

All demo data is synthetic or from public datasets with their licences recorded; teen Aadhaar
checks use mock-signed test data only.
