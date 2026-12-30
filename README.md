# SkyGuard

**Dynamic Flight Monitoring, Safety Intelligence & Dispatcher-Assisted Diversion Decision Support**

> **Disclaimer:** SkyGuard is an **educational aviation simulation and decision-support prototype**. It is **not** certified operational aviation software and must never be used for real-world flight dispatch, air traffic control, or navigation.

## Overview
SkyGuard goes beyond conventional flight trackers by combining real-time flight simulation, deterministic safety rule evaluation, global airport reference intelligence (86,601 OurAirports records), live weather visualization (AviationWeather.gov & RainViewer), universal aircraft specification lookup, an event-triggered **LangGraph** agentic supervisor backed by **PostgreSQL 16** durable checkpointing, and a **human-in-the-loop dispatcher approval workflow** before executing any diversion.

## Main Features
- **Global Airport Intelligence:** 86,601 airports, 49,959 runways, 30,427 frequencies, and 11,008 navaids from OurAirports (`skyguard_airports.db`).
- **Aircraft Simulation Engine:** Great-circle stepping, fuel burn, flight phases, run-ID stale protection, WebSocket telemetry, and bright-yellow MapLibre DOM aircraft markers.
- **Live Weather Intelligence & Visualization:** AviationWeather.gov METAR/TAF/SIGMET/AIRMET + RainViewer radar tiles + 5 independently toggleable map layers (`precipitation`, `advisories`, `wind` arrows, `clouds`, `temperature`).
- **Safety Intelligence & Diversion Engine:** Rule-based safety evaluation with event deduplication, candidate discovery, suitability checks, deterministic ranking, and explicit `UNKNOWN` / `INSUFFICIENT_DATA` handling.
- **LangGraph Agentic Supervisor & PostgreSQL 16 Checkpointing:** Zero-LLM nominal path, parallel weather & alternate branches, native `interrupt()` pause, `Command(resume=...)` resumption (`APPROVE`, `MODIFY`, `REJECT`, `HOLD`), separate explicit execution gate, and append-only audit log.
- **Fleet Manager & Aircraft Model Intelligence:** 22-entry verified catalogue plus external Wikipedia specification lookup with provenance badges and conflict detection.
- **Flight Planner, Monitoring & Historical Replay:** Immutable plan snapshots, unified event timeline (`REAL`/`SIMULATED`/`SYSTEM`), and isolated historical track replay.
- **Failures, Recovery & Environmental Conditions:** Comprehensive 77-scenario catalogue (`14 IMPLEMENTED`, `23 PARTIAL`, `40 CATALOGUE_ONLY` strictly rejected with `HTTP 422`), 6 in-flight recoverable conditions (`skyguard_recovery.db`), and natural-language interpreter explicitly labelled `deterministic_fallback`.

## Technology Stack
- **Frontend:** React 19, Vite 8, Tailwind CSS 4, MapLibre GL JS 6, Axios, React Router, Lucide React
- **Backend:** Python 3.12, FastAPI, Uvicorn, Pydantic, HTTPX, Asyncio
- **Orchestration & Checkpointing:** LangGraph 1.3.6, `AsyncPostgresSaver`, PostgreSQL 16 (Docker), `psycopg 3`
- **Local Domain Databases:** 11 SQLite WAL databases in `data/`

## Setup & Running (Windows)

### 1. Prerequisites
- Python 3.11+ (`backend/.venv` uses 3.12.14)
- Node.js & npm
- Docker Desktop (for PostgreSQL 16 durable checkpoints)

### 2. Start PostgreSQL 16
```powershell
Copy-Item .env.docker.example .env
# Edit .env and set a strong local POSTGRES_PASSWORD
docker compose up -d skyguard-postgres
docker compose ps   # wait for healthy
```

### 3. Configure & Start Backend
Copy the same PostgreSQL variables into `backend/.env` along with:
```text
LANGGRAPH_CHECKPOINT_ENABLED=true
LANGGRAPH_CHECKPOINT_REQUIRED=true
```
On Windows, **`psycopg 3` async mode requires `SelectorEventLoop`**, so start the backend via `run_server.py`:
```powershell
Set-Location backend
.\.venv\Scripts\python.exe run_server.py
```

### 4. Start Frontend
```powershell
Set-Location frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```
Open `http://127.0.0.1:5173/` and verify:
- `GET http://127.0.0.1:8000/api/health`
- `GET http://127.0.0.1:8000/api/health/checkpoints`
- `GET http://127.0.0.1:8000/api/agentic/status`

## Documentation
- **[Comprehensive Technical PDF](docs/SKYGUARD_COMPREHENSIVE_TECHNICAL_DOCUMENTATION.pdf)** (26 chapters, 167 APIs, vector diagrams & verified screenshots)
- **[Markdown Technical Manual](docs/SKYGUARD_COMPREHENSIVE_TECHNICAL_DOCUMENTATION.md)**
- **[Phase 10K Exhaustive Audit Report](docs/PHASE_10K_EXHAUSTIVE_AUDIT_REPORT.md)**
- **[Phase 10K.1 Live PostgreSQL Verification](docs/PHASE_10K_1_LIVE_POSTGRESQL_VERIFICATION_REPORT.md)**
- **[Phase 10K 77-Scenario Audit Matrix (CSV)](docs/PHASE_10K_SCENARIO_AUDIT_MATRIX.csv)**
- **[Phase 10I Final Acceptance Report](docs/PHASE_10I_FINAL_ACCEPTANCE_REPORT.md)**
- **[LangGraph Integration Architecture](docs/LANGGRAPH_INTEGRATION_ARCHITECTURE.md)**
- **[PostgreSQL Checkpoint Setup](docs/POSTGRESQL_CHECKPOINT_SETUP.md)**
- **[Editable Mermaid Diagrams](docs/SKYGUARD_ARCHITECTURE_DIAGRAMS/)**

## Testing
```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -v   # 106 passed, 1 benign warning (Phase 10K)
Set-Location ..\frontend
npm run build                             # built in 814 ms
```

## Known Limitations
- Educational prototype — **not** certified operational aviation software.
- No NOTAM provider, live ILS feed, real-time runway closure feed, or fuel-service feed (`UNKNOWN`).
- OpenSky live REST and historical Trino credentials are not configured.
- No paid external LLM API configured (`deterministic_fallback`).
