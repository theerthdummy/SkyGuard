# SkyGuard — Phase 10K.1 Live Docker PostgreSQL & LangGraph Durability Verification Report

**Verification Date:** 2026-12-30  
**Overall Result:** **PASS** (all acceptance criteria verified live against Docker PostgreSQL 16.16 `AsyncPostgresSaver`; `MemorySaver` was **not** used)  
**Classification:** Educational aviation simulation and decision-support prototype (**NOT** certified operational aviation software).

---

## 1. Docker & PostgreSQL 16 Infrastructure

| Item | Verified Value |
| :--- | :--- |
| Docker Engine | `29.1.5` |
| Compose Service | `skyguard-postgres` (single existing instance in `docker-compose.yml`) |
| Image & Container Status | `postgres:16-alpine` · `healthy` |
| PostgreSQL Version | `PostgreSQL 16.16 on x86_64-pc-linux-musl, compiled by gcc (Alpine 15.2.0) 15.2.0, 64-bit` |
| Port Binding | `127.0.0.1:5432->5432/tcp` (localhost only) |
| Persistent Volume | `skyguard_postgres_data` (`local` driver, `/var/lib/docker/volumes/skyguard_postgres_data/_data`) |
| Backend Connection (no secrets) | `host=127.0.0.1`, `port=5432`, `db=skyguard_checkpoints`, `user=skyguard_app`, `enabled=true`, `required=true` |
| Event Loop (Windows) | `WindowsSelectorEventLoopPolicy` via `backend/run_server.py` |

### Checkpoint Table Row Counts (Before vs. After Verification)

| Table | Before Phase 10K.1 | After Phase 10K.1 |
| :--- | ---: | ---: |
| `checkpoint_migrations` | `10` | `10` |
| `checkpoints` | `38` | `82` |
| `checkpoint_blobs` | `132` | `285` |
| `checkpoint_writes` | `326` | `715` |

---

## 2. Live Backend Health & Checkpointer Verification

Verified against the running FastAPI backend (`backend/run_server.py` on `127.0.0.1:8000`):

- **`GET /api/health`** → `{"status":"healthy","application":"SkyGuard","version":"0.1.0"}`
- **`GET /api/health/checkpoints`** → `provider="postgres_async"`, `durable=true`, `available=true`, `healthy=true`, `database_available=true`, `schema_initialized=true`, `pool={"min_size":1,"max_size":5,"timeout_seconds":5.0,"open":true}`, `error=null`
- **`GET /api/agentic/status`** → `enabled=true`, `provider="postgres_async"`, `durable=true`, `available=true`, `human_approval_interrupt="enabled"`, `approval_resume_implemented=true`, `autonomous_execution=false`

---

## 3. Fresh 4-Process Live Durable Workflow Test (`wf-10k1-1fa4fda5`)

Executed with **real `SupervisorNodes` (OurAirports 86,601-airport DB + diversion ranking)**, **real PostgreSQL 16 `AsyncPostgresSaver`**, **real `SimulationManager`**, and an **isolated temporary SQLite audit DB** so existing user project records were untouched.

| Stage (Separate OS Process) | Verified Result |
| :--- | :--- |
| **Stage 1: Create & Interrupt** | Fresh workflow `wf-10k1-1fa4fda5` triggered on `FUEL_CRITICAL` (`SG10K1`, `VOHS → VIDP`). `triage_decision="INVESTIGATE"`, parallel branches completed (`weather_at` & `alternate_at`), `5` real OurAirports candidates ranked (`VOHY`, `VODG`, `VOHS`, `VOBR`, `VOKU`), paused at native `interrupt()` → `PENDING_APPROVAL` persisted in PostgreSQL (`durable=true`, `provider="postgres_async"`). |
| **Stage 2: Process Restart 1 → Recover & MODIFY** | Brand-new OS process recovered `PENDING_APPROVAL` from PostgreSQL via `aget_pending_approval()`. Submitted `MODIFY` → `VODG` → resumed to `MODIFIED`. Duplicate `APPROVE` submission strictly rejected with `WorkflowConflictError`. |
| **Stage 3: Process Restart 2 → Stale Guard & Execute** | Second brand-new OS process recovered `MODIFIED` from PostgreSQL. Stale `run_id` execution (`stale-run-99999`) strictly rejected with `WorkflowConflictError`. Separate `execute_diversion()` executed on real `SimulationManager`: `execution_status="EXECUTED"`, `SG10K1.destination_icao == "VODG"` (`route_modified=true`). Append-only audit trail recorded `["WORKFLOW_CREATED", "MODIFY", "EXECUTE_REJECTED_STALE", "EXECUTE_DIVERSION"]`. |
| **Stage 4: Concurrent PG Workflows** | `4` concurrent fresh workflows (`wf-10k1-conc-0-2ef55b`, `wf-10k1-conc-1-de8186`, `wf-10k1-conc-2-a7d160`, `wf-10k1-conc-3-ae5caa`) across isolated aircraft (`AC10K0`–`AC10K3`) all paused cleanly at `PENDING_APPROVAL` with zero cross-contamination. |

---

## 4. PostgreSQL Container Restart & Pool Reconnection Test

1. Executed `docker compose restart skyguard-postgres` while the FastAPI backend stayed running.
2. Container restarted to `healthy` with all persisted checkpoint rows intact (`checkpoints: 82`, `wf-10k1-1fa4fda5: 7` checkpoints).
3. First immediate `GET /api/health/checkpoints` detected the stale closed TCP socket and reported `healthy=false, error="OperationalError"` (fail-honest).
4. Next `GET /api/health/checkpoints` automatically reconnected via `psycopg_pool`: `healthy=true, database_available=true, error=null`.
5. `GET /api/agentic/workflows/wf-10k1-1fa4fda5` read back the exact persisted `MODIFIED` state (`selected_alternate="VODG"`, `dispatcher_decision.action="MODIFY"`, `5` ranked alternates, parallel timestamps, and provenance) through the running FastAPI backend.

---

## 5. Remaining Limitations

- **Phase 10J Recovery tab browser UI** was not re-clicked live in a browser during this backend/PostgreSQL verification pass.
- **Unconfigured external feeds:** NOTAM provider, live ILS feed, real-time runway closure feed, airport fuel-availability feed (`UNKNOWN`), OpenSky live REST & Trino historical credentials, and paid external LLM APIs (`deterministic_fallback`).
- **One transient reconnect call:** Immediately after an abrupt PostgreSQL container restart, the very first pooled query surfaces `OperationalError` before `psycopg_pool` evicts the dead socket and reconnects on the following call.
