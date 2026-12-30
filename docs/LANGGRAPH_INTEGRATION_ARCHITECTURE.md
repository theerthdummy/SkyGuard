# SkyGuard Phase 10G.1 — LangGraph Integration Architecture & Audit

> **Status:** Audit & dependency preparation only. **No LangGraph graph nodes, checkpoint connections, or autonomous route changes are implemented in this phase.**

## 1. Existing Architecture Inventory (Verified)

### 1.1 FastAPI Entry Point & Lifecycle
- **File:** `backend/app/main.py` (`create_app()`, `app = create_app()`)
- **Routers mounted:** `/api/health`, `/api/historical`, `/api/aviation`, `/api/conditions`, `/api/airports`, `/api/aircraft`, `/api/navigation`, `/api/performance`, `/api/safety`, `/api/simulations`, `/api/decision-support`, `/api/dispatch`, `/api/diversion`, `/api/fleet`, `/api/flight-plans`, `/api/monitoring`, `/api/replay`, `/api/traffic`, `/api/weather`, plus WebSocket router `simulation_ws_router`.
- **Current callback wiring inside `create_app()`:**
  - `sim_manager.set_track_callback(...)` → `track_recorder.record_simulated(sim_id, ac_list, force=force)`
  - `traffic_service.on_traffic_batch` → `track_recorder.record_real_batch(ac_list)`
  - `diversion_service.state_provider = _snapshot_provider`
  - `safety_engine.on_event_created = diversion_service.handle_safety_event`

### 1.2 Simulation Manager & WebSocket Telemetry
- **Files:** `backend/app/simulation/engine.py`, `backend/app/api/websocket/simulation_ws.py`
- **Key classes & methods:**
  - `SimulationManager`: `create()`, `get(simulation_id)`, `list_all()`, `divert_aircraft(...)`, `set_track_callback(callback)`, `seed_default()`
  - `SimulationInstance`: `start()`, `pause()`, `resume()`, `stop()`, `reset()`, `inject_failure(...)`, `clear_failures(aircraft_id)`, `set_speed(speed_multiplier)`, `divert_aircraft(...)`, `step(dt_sim_seconds)`, `snapshot()`
  - `SimulationConnectionManager` (`ws_manager`): `connect()`, `disconnect()`, `client_count()`, `broadcast()`
  - WebSocket route: `/ws/simulations/{simulation_id}` streams `simulation_update` payloads built from `inst.snapshot()` and `inst.events[-50:]` (authoritative `run_id` guard protects against stale runs).

### 1.3 Safety Engine & Event Callbacks
- **File:** `backend/app/safety/engine.py`
- **Class:** `SafetyEngine` (`safety_engine` singleton in `app/api/routes/safety.py`)
- **Callback hook:** `self.on_event_created = None` (currently wired directly to `diversion_service.handle_safety_event`).
- **Deduplication:** `_active_dedup: dict[tuple[str, str], str]` keyed by `(aircraft_id, rule_id)` skips duplicate open/acknowledged alerts.
- **Rules (`SAFETY_RULES`):** `FUEL_CRITICAL`, `FUEL_LOW`, `FUEL_CAUTION`, `FUEL_INSUFFICIENT_ROUTE`, `FUEL_MISSING`, `POSITION_MISSING`, `DATA_STALE`, `SPEED_ANOMALY`, `CONFLICT_ADVISORY`, `ROUTE_MISSING` (plus runtime weather & failure events).

### 1.4 Diversion Engine, Orchestrator & Ranking
- **Package:** `backend/app/diversion/`
  - `trigger.py`: `should_trigger_diversion(event: SafetyEvent, policy: TriggerPolicy) -> tuple[bool, str]`
  - `candidate_finder.py`: `find_candidates(snapshot, airport_repo, radius_nm, max_candidates)`
  - `suitability.py`: `evaluate_candidate(candidate, snapshot, reserve_minutes, weather_service)`
  - `ranking.py`: `rank_candidates(evaluated, weights) -> tuple[list, str | None, str]`
  - `provenance.py`: `collect_provenance(...)`
  - `orchestrator.py`: `DiversionService` (`handle_safety_event`, `reassess`, `apply_decision`, `status_summary`)
  - `repository.py`: `DiversionRepository` (`data/skyguard_diversion.db`)
- **Execution endpoint:** `POST /api/diversion/analyses/{analysis_id}/execute` in `backend/app/api/routes/diversion.py` — enforces:
  1. `rec.status == DiversionAnalysisStatus.APPROVED` (otherwise `409 Conflict`).
  2. `rec.simulation_run_id == inst.run_id` (otherwise `409 Conflict` stale diversion rejection).
  3. Calls `sim_manager.divert_aircraft(...)` only after approval.

### 1.5 Weather, Fuel, Navigation, Dispatch & Monitoring
- **Weather (`backend/app/weather/service.py`):** `WeatherIntelligenceService` — `get_metar(station_id)`, `get_taf(station_id)`, `get_advisories(hazard=None)`, `get_airport_weather(airport_ident)`, `assess_route(req)`.
- **Fuel (`backend/app/aviation/fuel_engine.py`):** `compute_fuel_percentage`, `compute_fuel_consumed`, `compute_endurance_seconds`, `PerformanceRegistry`.
- **Navigation (`backend/app/aviation/navigation_engine.py`):** `calculate_eta_seconds`, `NavigationEngine` (`plan_route`, `get_route`, `get_summary`, `get_aircraft_navigation_status`).
- **Dispatch (`backend/app/database/dispatch_repository.py`):** `DispatchRepository` (`create_pending`, `apply_decision`, `get`, `list_decisions`, `get_history`, `summary`) persisted in `data/skyguard_dispatch.db`.
- **Monitoring (`backend/app/database/monitoring_repository.py`):** `MonitoringRepository` (`record_event`, `record_many`, `get_event`, `list_events`, `count_all`) persisted in `data/skyguard_monitoring.db`.

### 1.6 Existing SQLite Databases (`data/`)
All existing SQLite WAL databases remain untouched and authoritative for their domains:
- `skyguard_airports.db` (86,601 global OurAirports records)
- `skyguard_dispatch.db` (human-in-the-loop approvals & audit history)
- `skyguard_diversion.db` (diversion analyses & decisions)
- `skyguard_fleet.db` (saved fleet aircraft configs)
- `skyguard_flight_plans.db` (saved flight plans)
- `skyguard_historical_imports.db` (Phase 10E Trino import tracking)
- `skyguard_monitoring.db` (unified operational event timeline)
- `skyguard_tracks.db` (Phase 7 replay tracks)
- `skyguard_weather.db` (Phase 8 cached observations/advisories)

---

## 2. Proposed LangGraph Integration Boundary

```mermaid
flowchart TD
    SE[SafetyEngine.on_event_created] --> Gate[should_trigger_diversion]
    Gate -->|Nominal / LOW / INFO| Nominal[Exit: Zero LLM Calls]
    Gate -->|Qualifying HIGH/CRITICAL| Dedup[Workflow Dedup & run_id Guard]
    Dedup --> StateInit[Load Snapshot, Fuel, Route]
    StateInit --> WxBranch[Parallel: WeatherIntelligenceService]
    StateInit --> AltBranch[Parallel: candidate_finder + suitability + ranking]
    WxBranch --> Join[Merge Evidence & Check Hard Safety Rules]
    AltBranch --> Join
    Join --> Explain[Optional Advisory Summary Node]
    Explain --> HITL[interrupt: Human Dispatcher Approval]
    HITL -->|APPROVED| ExecGuard[Verify run_id + APPROVED]
    HITL -->|MODIFICATION_REQUESTED| ReRank[Re-evaluate Selected Alternate]
    ReRank --> HITL
    HITL -->|REJECTED| Close[Record Rejection & Audit Event]
    ExecGuard --> Divert[sim_manager.divert_aircraft]
    Divert --> Mon[MonitoringRepository.record_event]
```

### Existing vs. Planned Responsibilities
| Responsibility | Status | Owner |
| :--- | :--- | :--- |
| Deterministic safety rules & alert creation | **Existing (Unchanged)** | `SafetyEngine` |
| Trigger eligibility filtering | **Existing (Unchanged)** | `diversion/trigger.py` |
| Candidate airport lookup, suitability, ranking | **Existing (Unchanged)** | `diversion/candidate_finder.py`, `suitability.py`, `ranking.py` |
| Weather METAR/TAF/SIGMET fetching & freshness | **Existing (Unchanged)** | `WeatherIntelligenceService` |
| Fuel & great-circle navigation math | **Existing (Unchanged)** | `fuel_engine.py`, `navigation_engine.py` |
| Route diversion execution & `run_id` guard | **Existing (Unchanged)** | `SimulationManager.divert_aircraft` |
| Approval audit ledger | **Existing (Unchanged)** | `DispatchRepository` |
| Orchestration graph, parallel fan-out, `interrupt()`/resume, checkpointing | **Planned (Phase 10G.2+)** | LangGraph `StateGraph` |

### Key Orchestration Behaviors (Planned)
1. **Event-triggered only:** Invoked strictly via `SafetyEngine.on_event_created` for qualifying events.
2. **Nominal-flight path:** Zero LLM calls; `should_trigger_diversion()` short-circuits immediately for `INFO`/`LOW`, resolved, or ineligible events.
3. **Parallel investigation:** Weather assessment (`WeatherIntelligenceService`) and alternate evaluation (`find_candidates` + `evaluate_candidate` + `rank_candidates`) execute concurrently and merge into a single state snapshot.
4. **Human-in-the-loop pause:** Graph pauses at LangGraph `interrupt()` awaiting explicit dispatcher `APPROVED`, `REJECTED`, or `MODIFICATION_REQUESTED` decision.
5. **Alternate modification & resumption:** `MODIFICATION_REQUESTED` routes back through candidate validation before interrupting again for final sign-off.
6. **Post-approval execution:** Re-verifies `approval_status == APPROVED` and `inst.run_id == state["simulation_run_id"]` before calling `sim_manager.divert_aircraft()`.
7. **Idempotency & stale-event protection:** Keyed by `workflow_id` (unique per `source_event_id`) and bound to `simulation_run_id`. Stale events from superseded runs abort safely without mutating state.
8. **Error handling & recovery:** External provider failures degrade gracefully to `INSUFFICIENT_DATA` / `UNKNOWN` — never fabricating data or bypassing approval.

---

## 3. Proposed Typed Graph State (`TypedDict` / Pydantic)

| Field | Mutability | Authorization / Owner | Notes |
| :--- | :--- | :--- | :--- |
| `workflow_id` | **Immutable** | Orchestrator at creation | Unique ID (`wf-<hex>`), thread ID for checkpointer |
| `simulation_run_id` | **Immutable** | Orchestrator at creation | Bound to `SimulationInstance.run_id` |
| `aircraft_id` | **Immutable** | Source event | Aircraft identifier |
| `source_event_id` | **Immutable** | `SafetyEngine` | Dedup key preventing duplicate workflows |
| `event_category` | **Immutable** | `SafetyEngine` | e.g., `FUEL_CRITICAL`, `FUEL_LEAK_AIRBORNE` |
| `event_severity` | **Immutable** | `SafetyEngine` | `MODERATE` / `HIGH` / `CRITICAL` |
| `aircraft_telemetry` | Node-updated | Snapshot node | Position, altitude, speed, heading, phase |
| `destination` | Node-updated | Snapshot / exec node | Original destination ICAO |
| `fuel_state` | Node-updated | Fuel node | Remaining, capacity, flow, endurance (`None` preserved) |
| `weather_evidence` | Node-updated | Weather node | METAR/TAF/SIGMET + freshness/provenance |
| `candidate_airports` | Node-updated | Candidate node | Raw airports from `skyguard_airports.db` |
| `ranked_alternates` | Node-updated | Ranking node | Scored candidates with hard-constraint flags |
| `selected_alternate` | **Dispatcher-auth** | Dispatcher (or recommended default) | Cannot execute without `APPROVED` |
| `dispatcher_decision` | **Dispatcher-auth** | Human dispatcher only | Actor ID, action, reason, notes, timestamp |
| `approval_status` | **Dispatcher-auth** | Human dispatcher only | `PENDING_REVIEW` / `APPROVED` / `REJECTED` / `MODIFICATION_REQUESTED` |
| `execution_status` | Node-updated | Execution node | `NOT_EXECUTED` / `EXECUTED` / `REJECTED_STALE_RUN` / `FAILED` |
| `provenance` | Node-updated | All evidence nodes | `REAL` vs `SIMULATED`, source URLs, timestamps |
| `errors` | Append-only | All nodes | Structured non-fatal error log |
| `timestamps` | Node-updated | All nodes | `created_at`, `updated_at`, `interrupted_at`, `executed_at` |

---

## 4. PostgreSQL Checkpoint Preparation

### Environment Status (Audited)
- PostgreSQL server (`psql` / Windows service) is **NOT currently installed or running** in this environment.
- Python packages prepared in `backend/.venv`: `langgraph==1.3.6`, `langgraph-checkpoint-postgres==3.3.1`, `psycopg[binary]==3.3.11`, `psycopg-pool==3.3.4`.
- **No connection to PostgreSQL is attempted in Phase 10G.1.**

### Required Environment Variables (Proposed for Phase 10G.2+)
```text
LANGGRAPH_CHECKPOINT_ENABLED=false
LANGGRAPH_POSTGRES_DSN=postgresql://<user>:<password>@<host>:5432/skyguard_checkpoints
LANGGRAPH_POSTGRES_POOL_MIN=1
LANGGRAPH_POSTGRES_POOL_MAX=5
```
*Never hardcode credentials or commit `.env` files.*

### Connection Lifecycle & Migration Approach
- **Dedicated checkpoint DB:** Separate `skyguard_checkpoints` PostgreSQL database (does **not** replace any of the 9 SQLite WAL databases).
- **Lifecycle:** Managed via FastAPI `lifespan` async context manager opening an `AsyncConnectionPool` (only when `LANGGRAPH_CHECKPOINT_ENABLED=true`) and closing cleanly on shutdown.
- **Setup/migration:** Call `await checkpointer.setup()` once during controlled startup/CLI migration to create LangGraph's checkpoint tables idempotently.
- **Local dev option:** Run PostgreSQL 16 via Docker (`docker run -d --name skyguard-pg -e POSTGRES_DB=skyguard_checkpoints -p 5432:5432 postgres:16`) or native installer; keep `LANGGRAPH_CHECKPOINT_ENABLED=false` (with fallback checkpointer only in dev tests) until configured.
- **Production:** Managed PostgreSQL with TLS (`sslmode=require`), least-privilege credentials, automated backups, and connection pooling.

---

## 5. Mandatory Safety Invariants
1. **No autonomous route changes:** Only `APPROVED` decisions may invoke `sim_manager.divert_aircraft()`.
2. **Stale-run protection:** Verify `inst.run_id == state["simulation_run_id"]` before execution.
3. **Zero fabrication:** Never invent runway availability, ILS capability, NOTAM status, or fuel values.
4. **Preserve unknowns:** Maintain `UNKNOWN` / `INSUFFICIENT_DATA` / `None` explicitly.
5. **No duplicate workflows:** One workflow per qualifying `source_event_id`.
6. **Provenance separation:** Keep `REAL` and `SIMULATED` data clearly tagged at all times.
7. **Deterministic safety authority:** `SafetyEngine` and hard suitability constraints remain authoritative; an LLM cannot override them.

---

## 6. Risks & Incompatibilities
- **PostgreSQL unavailable locally:** Requires local Docker/Postgres installation before durable Postgres checkpointing can be exercised end-to-end.
- **Sync vs. async boundary:** `SafetyEngine._record_event` is synchronous while LangGraph Postgres checkpointers (`AsyncPostgresSaver`) and `WeatherIntelligenceService` are async; Phase 10G.2 must bridge carefully via background task scheduling rather than blocking the simulation tick loop.
- **Double-trigger risk:** Once LangGraph wraps `SafetyEngine.on_event_created`, the existing direct `safety_engine.on_event_created = diversion_service.handle_safety_event` binding must be gated or routed through the orchestrator to avoid duplicate analyses.
- **Windows event loop:** `psycopg` async mode on Windows requires `SelectorEventLoop` (or synchronous `PostgresSaver` inside worker threads) — must be validated in Phase 10G.2.
