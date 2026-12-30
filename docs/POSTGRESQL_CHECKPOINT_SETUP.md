# SkyGuard PostgreSQL 16 Durable Checkpointing Setup (Phase 10H.1)

This guide covers local setup of **PostgreSQL 16** in Docker for durable **LangGraph `AsyncPostgresSaver`** checkpoints.

> **Important:** PostgreSQL is used **only** for LangGraph workflow checkpoints (`skyguard_checkpoints`). All 9 existing SQLite WAL databases in `data/` remain untouched.

## 1. Prerequisites
- **Docker Desktop** (Windows/macOS) or Docker Engine + Compose v2 (Linux) running.
- Verify: `docker version` and `docker compose version`.

## 2. Environment Configuration
1. Copy `.env.docker.example` to `.env` in the **project root** and set a strong local password:
   ```text
   POSTGRES_HOST=127.0.0.1
   POSTGRES_PORT=5432
   POSTGRES_DB=skyguard_checkpoints
   POSTGRES_USER=skyguard_app
   POSTGRES_PASSWORD=<your-strong-local-password>
   ```
2. Copy the same values into `backend/.env` (or export them in your shell) along with:
   ```text
   LANGGRAPH_CHECKPOINT_ENABLED=true
   LANGGRAPH_CHECKPOINT_REQUIRED=false
   LANGGRAPH_POSTGRES_POOL_MIN=1
   LANGGRAPH_POSTGRES_POOL_MAX=5
   LANGGRAPH_POSTGRES_CONNECT_TIMEOUT=5.0
   ```
3. Never commit `.env` or real passwords (already excluded by `.gitignore`).

## 3. Starting & Stopping PostgreSQL
From the project root (`d:\Projects\SkyGuard`):
```powershell
# Start in background
docker compose up -d skyguard-postgres

# Check health & logs
docker compose ps
docker logs skyguard-postgres --tail 20

# Stop (keeps named volume & data intact)
docker compose stop skyguard-postgres

# Start again
docker compose start skyguard-postgres
```
- Bound strictly to `127.0.0.1:5432` (never publicly exposed).
- Persistent named volume: `skyguard_postgres_data`.

## 4. Database Initialization & Backend Integration
- On FastAPI startup (`lifespan` in `backend/app/main.py`), when `LANGGRAPH_CHECKPOINT_ENABLED=true`:
  1. `PostgresPoolManager` opens a psycopg 3 `AsyncConnectionPool` (`autocommit=True`, `prepare_threshold=0`).
  2. Verifies readiness with `SELECT 1`.
  3. `PostgresCheckpointerProvider.initialize()` calls `await checkpointer.setup()` **once** to create LangGraph's checkpoint tables idempotently.
  4. On shutdown, the pool closes cleanly.
- **No silent fallback:** When `LANGGRAPH_CHECKPOINT_REQUIRED=true`, startup fails clearly if PostgreSQL is unavailable rather than falling back to `MemorySaver`.
- **Unit tests:** `InMemoryCheckpointerProvider` remains available for isolated tests.

## 5. Health Check Endpoint
`GET /api/health/checkpoints` returns provider name, durability flag, connection health, schema initialization state, and pool configuration — **never** passwords or DSNs.

## 6. Windows Asyncio Note
On Windows, `psycopg` async mode requires `SelectorEventLoop` (`asyncio.WindowsSelectorEventLoopPolicy()`). Keep this scoped to standalone scripts or test harnesses rather than mutating unrelated global policies.

## 7. Troubleshooting
- **Connection refused:** Confirm Docker Desktop is running and `docker compose ps` reports `healthy`.
- **Auth failed:** Confirm `POSTGRES_USER` and `POSTGRES_PASSWORD` in `backend/.env` match `.env` used when the volume was first initialized.
- **Reset volume (destroys checkpoints only):** `docker compose down -v` followed by `docker compose up -d skyguard-postgres`.
