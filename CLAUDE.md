# askbase
Purpose: Text-to-SQL agent over Postgres: read-only, SQL shown, every query validated on its AST.
Stack: Python 3.10+, FastAPI, sqlglot, pgvector, Streamlit UI, Claude Sonnet 5.6 / Haiku 5.5, Docker.

## Commands
- Install: `pip install -e ".[ui,dev]"`
- Run: `docker compose --env-file .env up -d --build` (UI :8813, API :8812/docs)
- Test: `docker run -d --name askbase-test-pg -e POSTGRES_PASSWORD=testadmin -p 127.0.0.1:55432:5432 pgvector/pgvector:pg16` then `pytest -q`
- Lint/format: none configured
- Single test: `pytest tests/<file>.py::<test> -q`; benchmark replay gate runs in CI from a recorded cassette (scripts/run_benchmark.sh)

## Conventions
- The guard (parse, validate, forced LIMIT, regenerated SQL, read-only role askbase_ro) is the core; never trust model SQL.
- SQL is written live by Sonnet 5.6, but every recording (and so every benchmark score) is from Sonnet 5.5. `RECORDED_ON` in app/llm.py lets 5.6 replay them; remove it once 5.6 is recorded.
- Demo spends about $0.10/day; recorded questions replay free. Keys are per-request, never stored or logged.
- Deploy is manual on the server after merge (rebuild images).

## Never
- Relax the guard, role permissions or the 5 s timeout; log or record user API keys.
- Run live benchmarks (real money) unless asked; commit .env.

Superpowers rules from the workspace CLAUDE.md apply here too.
