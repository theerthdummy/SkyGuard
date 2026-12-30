# SkyGuard: Comprehensive Technical Documentation & Reference Manual

**Subtitle:** Dynamic Flight Monitoring, Safety Intelligence and Dispatcher-Assisted Diversion Decision Support  
**Version:** 0.1.0 (Phase 11A Foundation Complete)  
**Classification:** Educational Aviation Simulation & Decision-Support Prototype (**NOT certified operational aviation software**)

---

## Chapter 1: Project Introduction
SkyGuard is an educational, agentic flight dispatch monitoring and diversion decision-support platform designed for simulated and reference aviation workflows. Unlike conventional flight trackers that only plot positions, SkyGuard continuously evaluates aircraft state against deterministic safety rules, triggers parallel weather and alternate-airport investigations upon qualifying alerts, persists durable LangGraph workflows in PostgreSQL 16, and enforces human-in-the-loop dispatcher approval before any route diversion occurs.

## Chapter 2: System Overview
SkyGuard separates responsibilities cleanly across a full-screen React + MapLibre frontend, a FastAPI backend hosting deterministic aviation engines and a LangGraph supervisor, 11 domain-isolated SQLite WAL databases, a PostgreSQL 16 checkpoint store, and keyless/env-gated external reference providers.

## Chapter 3: Technology Stack
- **Frontend:** React 19.3.1, Vite 8.4.6, JavaScript (ES Modules), Tailwind CSS 4.3.5, MapLibre GL JS 6.23.1, Axios 1.23.0, React Router DOM 7.18.8, Lucide React 1.96.0.
- **Backend:** Python 3.12.14, FastAPI 0.168.4, Uvicorn 0.58.0, Pydantic 2.14.4, HTTPX 0.29.0, Asyncio (`SelectorEventLoop` via `backend/run_server.py` on Windows).
- **Persistence:** SQLite WAL (11 domain databases) + PostgreSQL 16.16 (Docker `postgres:16-alpine`), `psycopg[binary]==3.3.11`, `psycopg-pool==3.3.4`.
- **Orchestration:** `langgraph==1.3.6`, `langgraph-checkpoint-postgres==3.3.1`, `AsyncPostgresSaver`, native `interrupt()` and `Command(resume=...)`.
- **External Sources:** OurAirports CSV, AviationWeather.gov (METAR/TAF/ISIGMET/AIRSIGMET), RainViewer public radar XYZ tiles, Wikipedia API (`EXTERNAL_REFERENCE` aircraft specs), OpenSky REST & Trino (implemented, env-gated/unconfigured).

## Chapter 4: Backend Architecture
Entry point `backend/app/main.py` (`create_app()`) configures CORS, unhandled error handling, FastAPI `lifespan` (initializing `PostgresPoolManager`, `PostgresCheckpointerProvider`, `AgenticSupervisorService`, and `AgenticAuditRepository`), 21 REST routers (167 endpoints), WebSocket streaming (`/ws/simulations/{simulation_id}`), and non-blocking event bridges (`sim_manager.set_track_callback`, `traffic_service.on_traffic_batch`, and `safety_engine.on_event_created`).

## Chapter 5: Aircraft Simulation Engine
Implemented in `backend/app/simulation/engine.py` (`SimulationManager`, `SimulationInstance`) and `failure_catalog.py`. Tracks authoritative aircraft state (`latitude`, `longitude`, `altitude_ft`, `groundspeed_kts`, `heading_deg`, `vertical_rate_fpm`, `fuel_remaining_kg`, `flight_phase`, `active_failures`, immutable original route, and unique `run_id`). Lifecycle: `CREATED → RUNNING ⇄ PAUSED → STOPPED`, with `reset()` regenerating `run_id` and restoring the original scheduled route.

## Chapter 6: Navigation and Fuel Intelligence
Implemented in `backend/app/aviation/geo.py`, `navigation_engine.py`, and `fuel_engine.py`. Uses spherical Haversine/great-circle distance, initial/final bearings, great-circle route interpolation (splitting cleanly across the antimeridian), ETA computation, fuel percentage, burn calculation, and endurance estimation (`None` strictly preserved whenever inputs are unavailable).

## Chapter 7: Global Airport Intelligence
Ingested from OurAirports into `data/skyguard_airports.db` (`86,601` airports, `49,959` runways, `30,427` frequencies, `11,008` navaids, `249` countries, `3,989` regions). All records represent **reference data only** — operational runway availability, closures, NOTAMs, ILS serviceability, and fuel availability are **not** inferred.

## Chapter 8: Live and Historical Flight Traffic
Live OpenSky OAuth2 client (`app/aviation/opensky_client.py`) and historical OpenSky Trino provider (`app/historical/provider.py`, `trino==0.341.0`) are cleanly separated and strictly env-gated. Neither live nor Trino credentials are configured in this environment. Track recording (`app/replay/track_recorder.py`) writes sampled positions into `data/skyguard_tracks.db` (`1,717` points).

## Chapter 9: Safety Intelligence Engine
Implemented in `backend/app/safety/engine.py` (`SafetyEngine`). Evaluates deterministic rules (`FUEL_CRITICAL`, `FUEL_LOW`, `FUEL_CAUTION`, `FUEL_INSUFFICIENT_ROUTE`, `FUEL_MISSING`, `POSITION_MISSING`, `DATA_STALE`, `SPEED_ANOMALY`, `CONFLICT_ADVISORY`, `ROUTE_MISSING`) plus runtime failure and weather findings with `(aircraft_id, rule_id)` deduplication.

## Chapter 10: Weather Intelligence
Phase 8 (`backend/app/weather/`): normalizes real AviationWeather.gov METAR, TAF, ISIGMET, and AIRSIGMET records with freshness tracking (`FRESH`, `AGING`, `STALE`, `UNAVAILABLE`) and 120s TTL caching. Phase 10F/10F.1 (`weather/layers.py`, `AdvancedWeatherLayersSection.jsx`): 5 independently toggleable map layers (`precipitation` RainViewer radar `max_zoom: 7`, `advisories`, `wind` arrows, `clouds` dots/labels, `temperature` dots/labels). Discrete 19-station METAR observations are never misrepresented as continuous gridded fields.

## Chapter 11: Diversion Decision Engine
Implemented in `backend/app/diversion/` (`trigger.py`, `candidate_finder.py`, `suitability.py`, `ranking.py`, `provenance.py`, `orchestrator.py`, `repository.py`). Strictly event-triggered by qualifying `HIGH`/`CRITICAL` alerts. Discovers real nearby airports, computes relative position (`AHEAD`, `ABEAM`, `BEHIND`), evaluates hard suitability constraints, ranks deterministically, and refuses to recommend an airport when evidence is `INSUFFICIENT_DATA`.

## Chapter 12: LangGraph Agentic Supervisor
Implemented under `backend/app/agentic/` (`state.py`, `nodes.py`, `graph.py`, `service.py`). Typed `SupervisorState` uses parallel-safe `Annotated` reducers (`_merge_provenance`, `_merge_lists_append`, `_merge_dicts`, `operator.add`). Topology: `START → monitor_node → triage_router → [weather_notam_agent ‖ alternate_planner_agent] → merge_investigation_results → human_approval_gate → END`. Nominal events exit with zero investigation and zero LLM calls.

## Chapter 13: PostgreSQL Durable Checkpointing
Docker Compose (`docker-compose.yml`) runs `skyguard-postgres` (`postgres:16-alpine`, `PostgreSQL 16.16`) bound strictly to `127.0.0.1:5432` with named volume `skyguard_postgres_data`. `PostgresPoolManager` (`psycopg_pool.AsyncConnectionPool`) and `PostgresCheckpointerProvider` (`AsyncPostgresSaver`) run `await setup()` once during FastAPI `lifespan`. Verified live in Phase 10K.1 across 3 separate OS process restarts (`wf-10k1-1fa4fda5`), 4 concurrent workflows, duplicate/stale guards, and a live Docker container restart (`checkpoints: 38 -> 82`).

## Chapter 14: Human-in-the-Loop Dispatcher Approval
`human_approval_gate` calls native LangGraph `interrupt(review_request)` persisting `PENDING_APPROVAL` (never `COMPLETED`). Supported actions via `POST /api/agentic/workflows/{thread_id}/decision`: `APPROVE`, `MODIFY`, `REJECT`, `HOLD`. Resumes the exact paused thread via `Command(resume=decision_record)` under a per-thread `asyncio.Lock`.

## Chapter 15: Controlled Diversion Execution
Only `APPROVED` or `MODIFIED` workflows may proceed to the **separate** `POST /api/agentic/workflows/{thread_id}/execute` endpoint. Re-verifies candidate membership in persisted state, aircraft existence, idempotency, and live `SimulationInstance.run_id` before calling `SimulationManager.divert_aircraft()`. Stale resets return `HTTP 409`.

## Chapter 16: Monitoring and Historical Replay
Unified operational event timeline (`data/skyguard_monitoring.db`, `494` events) preserves `REAL`, `SIMULATED`, and `SYSTEM` origins. Historical Replay (`app/replay/replay_engine.py`, `data/skyguard_tracks.db`, `1,717` points) remains completely isolated from live simulation state.

## Chapter 17: Fleet Manager and Aircraft Model Intelligence
Phase 10B + 10F.2 (`backend/app/fleet/`): preserves the 22-entry verified catalogue (`VERIFIED_MANUFACTURER`) and extends lookup to arbitrary aircraft via `identification.py` and `wikimedia_provider.py` (`EXTERNAL_REFERENCE`, cached 1 hr, conflict detection, explicit `UNKNOWN` preservation).

## Chapter 18: Flight Planner
Phase 10C (`backend/app/flight_planner/`): creates, validates, saves, duplicates, and launches simulations from fleet aircraft using immutable configuration snapshots so later fleet edits never corrupt saved plans.

## Chapter 19: Failures and Environmental Conditions
Phase 10D/10D.1 + **Phase 10J** (`backend/app/conditions/`, `backend/app/conditions/recovery/comprehensive_catalog.py`, `simulation/failure_catalog.py`): **77 individually identifiable scenarios** across 8 categories (`14 IMPLEMENTED`, `23 PARTIAL`, `40 CATALOGUE_ONLY` strictly rejected with `HTTP 422`), 6 in-flight recoverable conditions persisted in `data/skyguard_recovery.db` with `triggers_auto_diversion=False`, unified 7-group natural-language interpreter explicitly labelled `deterministic_fallback`, and single-use confirmation gate. Audited 77/77 `PASS` in `docs/PHASE_10K_SCENARIO_AUDIT_MATRIX.csv`.

## Chapter 20: Frontend Architecture and User Interface
Full-screen `MapWorkspace.jsx` hosting a single persistent `SkyGuardMap.jsx` WebGL canvas (`OSM Dark` / `ArcGIS Gray` live toggle, red `#ef4444` airport dots, bright-yellow `#ffff00` DOM `Marker` for `SG302` with `requestAnimationFrame` interpolation), permanent left/right floating toolbars, independent panels, and compact `AgenticApprovalSection.jsx` inside `DispatcherApprovalsPanel`.

## Chapter 21: Database Architecture
| Database | Engine | Tables & Inspected Row Counts | Size | Primary Owner |
| :--- | :--- | :--- | ---: | :--- |
| `skyguard_agentic_audit.db` | SQLite WAL | `agentic_audit_log` (7), `agentic_workflow_executions` (2) | 28.0 KB | LangGraph Audit (`app/agentic/audit_repository.py`) |
| `skyguard_airports.db` | SQLite WAL | `airport_frequencies` (30427), `airports` (86601), `countries` (249), `ingestion_runs` (1), `navaids` (11008), `regions` (3989), `runways` (49959) | 39960.0 KB | Global Airports (`app/database/airport_db_repository.py`) |
| `skyguard_dispatch.db` | SQLite WAL | `dispatch_decision_history` (91), `dispatch_decisions` (48) | 64.0 KB | Phase 5 Dispatch (`app/database/dispatch_repository.py`) |
| `skyguard_diversion.db` | SQLite WAL | `diversion_analyses` (70), `diversion_history` (91) | 916.0 KB | Phase 9 Diversion (`app/diversion/repository.py`) |
| `skyguard_fleet.db` | SQLite WAL | `fleet_aircraft` (0) | 36.0 KB | Fleet Manager (`app/fleet/repository.py`) |
| `skyguard_flight_plans.db` | SQLite WAL | `flight_plans` (0) | 28.0 KB | Flight Planner (`app/flight_planner/repository.py`) |
| `skyguard_historical_imports.db` | SQLite WAL | `historical_imports` (0) | 20.0 KB | OpenSky Trino Imports (`app/historical/repository.py`) |
| `skyguard_monitoring.db` | SQLite WAL | `operational_events` (494) | 300.0 KB | Monitoring (`app/database/monitoring_repository.py`) |
| `skyguard_recovery.db` | SQLite WAL | `recovery_incident_audit` (1), `recovery_incidents` (1) | 28.0 KB | Phase 10J Recovery Incidents (`app/conditions/recovery/recovery_repository.py`) |
| `skyguard_tracks.db` | SQLite WAL | `aircraft_track_points` (1717) | 912.0 KB | Historical Replay (`app/database/track_repository.py`) |
| `skyguard_weather.db` | SQLite WAL | `weather_advisories` (123), `weather_observations` (9) | 212.0 KB | Weather Intelligence (`app/weather/repository.py`) |
| `skyguard_checkpoints` | PostgreSQL 16 (Docker) | `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations` (verified live in Phases 10H.1–10I) | Named volume | `AsyncPostgresSaver` (`app/agentic/checkpointer.py`) |

## Chapter 22: API Reference (167 Verified Endpoints)
#### `backend/app/api/routes/agentic.py` (7 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/status` |
| `GET` | `/workflows` |
| `GET` | `/workflows/{thread_id}` |
| `GET` | `/workflows/{thread_id}/approval` |
| `POST` | `/workflows/{thread_id}/decision` |
| `POST` | `/workflows/{thread_id}/execute` |
| `GET` | `/workflows/{thread_id}/history` |

#### `backend/app/api/routes/aircraft.py` (8 endpoints)
| Method | Route Path |
| :--- | :--- |
| `POST` | `` |
| `GET` | `` |
| `GET` | `/{aircraft_id}` |
| `PATCH` | `/{aircraft_id}/state` |
| `DELETE` | `/{aircraft_id}` |
| `GET` | `/{aircraft_id}/fuel` |
| `POST` | `/{aircraft_id}/fuel/calculate` |
| `GET` | `/{aircraft_id}/performance` |

#### `backend/app/api/routes/airports.py` (8 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/dataset/stats` |
| `GET` | `/dataset/coverage` |
| `GET` | `/map` |
| `GET` | `/nearby` |
| `GET` | `` |
| `GET` | `/{ident}/runways` |
| `GET` | `/{ident}/statistics` |
| `GET` | `/{ident}` |

#### `backend/app/api/routes/aviation.py` (8 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/status` |
| `GET` | `/traffic` |
| `GET` | `/weather/metar` |
| `GET` | `/weather/taf` |
| `GET` | `/weather/sigmets` |
| `GET` | `/airports` |
| `GET` | `/airports/{identifier}` |
| `GET` | `/airports/{identifier}/nearby` |

#### `backend/app/api/routes/conditions.py` (12 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/failures/catalogue` |
| `POST` | `/failures/interpret` |
| `POST` | `/interpret` |
| `POST` | `/interpret/confirm` |
| `GET` | `/randomized/failures` |
| `PUT` | `/randomized/failures` |
| `GET` | `/environment/catalogue` |
| `GET` | `/environment/events` |
| `POST` | `/environment/events` |
| `POST` | `/environment/events/{event_id}/resolve` |
| `GET` | `/randomized/environment` |
| `PUT` | `/randomized/environment` |

#### `backend/app/api/routes/decision_support.py` (5 endpoints)
| Method | Route Path |
| :--- | :--- |
| `POST` | `/assess/{aircraft_id}` |
| `GET` | `/recommendations` |
| `GET` | `/recommendations/{recommendation_id}` |
| `PATCH` | `/recommendations/{recommendation_id}/status` |
| `GET` | `/aircraft/{aircraft_id}/summary` |

#### `backend/app/api/routes/dispatch.py` (6 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/summary` |
| `POST` | `/decisions` |
| `GET` | `/decisions` |
| `GET` | `/decisions/{decision_id}` |
| `PATCH` | `/decisions/{decision_id}` |
| `GET` | `/decisions/{decision_id}/history` |

#### `backend/app/api/routes/diversion.py` (8 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/status` |
| `GET` | `/analyses` |
| `GET` | `/analyses/{analysis_id}` |
| `GET` | `/aircraft/{aircraft_id}` |
| `GET` | `/analyses/{analysis_id}/candidates` |
| `POST` | `/analyses/{analysis_id}/reassess` |
| `PATCH` | `/analyses/{analysis_id}/decision` |
| `POST` | `/analyses/{analysis_id}/execute` |

#### `backend/app/api/routes/fleet.py` (12 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/summary` |
| `GET` | `/catalogue` |
| `GET` | `/catalogue/{catalogue_id}` |
| `POST` | `/identify-model` |
| `POST` | `/specifications/lookup` |
| `POST` | `/validate` |
| `GET` | `/aircraft` |
| `GET` | `/aircraft/{aircraft_id}` |
| `POST` | `/aircraft` |
| `PATCH` | `/aircraft/{aircraft_id}` |
| `POST` | `/aircraft/{aircraft_id}/duplicate` |
| `DELETE` | `/aircraft/{aircraft_id}` |

#### `backend/app/api/routes/flight_plans.py` (8 endpoints)
| Method | Route Path |
| :--- | :--- |
| `POST` | `/validate` |
| `GET` | `` |
| `GET` | `/{plan_id}` |
| `POST` | `` |
| `PATCH` | `/{plan_id}` |
| `POST` | `/{plan_id}/duplicate` |
| `DELETE` | `/{plan_id}` |
| `POST` | `/{plan_id}/launch-simulation` |

#### `backend/app/api/routes/health.py` (2 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/health` |
| `GET` | `/health/checkpoints` |

#### `backend/app/api/routes/historical.py` (7 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/status` |
| `POST` | `/query/preview` |
| `POST` | `/import` |
| `GET` | `/imports` |
| `GET` | `/imports/{import_id}` |
| `GET` | `/flights` |
| `GET` | `/flights/{flight_id}/track` |

#### `backend/app/api/routes/monitoring.py` (5 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/summary` |
| `GET` | `/events` |
| `GET` | `/active-events` |
| `GET` | `/events/{event_id}` |
| `GET` | `/aircraft/{aircraft_id}/timeline` |

#### `backend/app/api/routes/navigation.py` (6 endpoints)
| Method | Route Path |
| :--- | :--- |
| `POST` | `/routes` |
| `GET` | `/routes/{route_id}` |
| `GET` | `/routes/{route_id}/summary` |
| `POST` | `/calculate-distance` |
| `POST` | `/calculate-bearing` |
| `GET` | `/aircraft/{aircraft_id}` |

#### `backend/app/api/routes/performance.py` (3 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/aircraft-types` |
| `POST` | `/aircraft-types` |
| `GET` | `/aircraft-types/{aircraft_type}` |

#### `backend/app/api/routes/recovery.py` (15 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/catalogue/comprehensive` |
| `GET` | `/catalogue/stats` |
| `POST` | `/scenarios/inject` |
| `GET` | `/incidents` |
| `GET` | `/stats` |
| `GET` | `/catalogue` |
| `POST` | `/inject` |
| `GET` | `/conditions` |
| `GET` | `/conditions/{condition_id}` |
| `POST` | `/conditions/{condition_id}/request-resolution` |
| `POST` | `/conditions/{condition_id}/approve` |
| `POST` | `/conditions/{condition_id}/reject` |
| `POST` | `/conditions/{condition_id}/execute` |
| `POST` | `/conditions/{condition_id}/escalate` |
| `GET` | `/conditions/{condition_id}/history` |

#### `backend/app/api/routes/replay.py` (10 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/availability` |
| `GET` | `/flights` |
| `GET` | `/flights/{aircraft_id}/summary` |
| `GET` | `/flights/{aircraft_id}/track` |
| `GET` | `/flights/{aircraft_id}/events` |
| `POST` | `/session/load` |
| `GET` | `/session` |
| `POST` | `/session/seek` |
| `PATCH` | `/session/speed` |
| `POST` | `/session/{action}` |

#### `backend/app/api/routes/safety.py` (6 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/rules` |
| `POST` | `/assess` |
| `GET` | `/aircraft/{aircraft_id}` |
| `GET` | `/events` |
| `GET` | `/events/{event_id}` |
| `PATCH` | `/events/{event_id}/status` |

#### `backend/app/api/routes/simulations.py` (13 endpoints)
| Method | Route Path |
| :--- | :--- |
| `POST` | `` |
| `GET` | `` |
| `GET` | `/{simulation_id}` |
| `POST` | `/{simulation_id}/start` |
| `POST` | `/{simulation_id}/pause` |
| `POST` | `/{simulation_id}/resume` |
| `POST` | `/{simulation_id}/stop` |
| `POST` | `/{simulation_id}/reset` |
| `PATCH` | `/{simulation_id}/speed` |
| `GET` | `/{simulation_id}/events` |
| `GET` | `/failures/catalog` |
| `POST` | `/{simulation_id}/aircraft/{aircraft_id}/failure` |
| `DELETE` | `/{simulation_id}/aircraft/{aircraft_id}/failure` |

#### `backend/app/api/routes/traffic.py` (4 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/status` |
| `GET` | `/live` |
| `GET` | `/viewport` |
| `GET` | `/aircraft/{icao24}` |

#### `backend/app/api/routes/weather.py` (13 endpoints)
| Method | Route Path |
| :--- | :--- |
| `GET` | `/status` |
| `GET` | `/metar/{station_id}` |
| `GET` | `/taf/{station_id}` |
| `GET` | `/advisories` |
| `GET` | `/airport/{airport_ident}` |
| `POST` | `/route-assessment` |
| `GET` | `/historical/{station_id}` |
| `GET` | `/layers` |
| `GET` | `/layers/{layer_id}/status` |
| `GET` | `/precipitation` |
| `GET` | `/wind` |
| `GET` | `/clouds` |
| `GET` | `/temperature` |

#### `backend/app/api/websocket/simulation_ws.py` (1 endpoints)
| Method | Route Path |
| :--- | :--- |
| `WEBSOCKET` | `/ws/simulations/{simulation_id}` |


## Chapter 23: Installation and Setup
1. **Prerequisites:** Python 3.11+ (`backend/.venv` uses 3.12.14), Node.js + npm, Docker Desktop.
2. **PostgreSQL:** Copy `.env.docker.example` to `.env`, set `POSTGRES_PASSWORD`, run `docker compose up -d skyguard-postgres`.
3. **Backend:** Copy matching vars + `LANGGRAPH_CHECKPOINT_ENABLED=true` into `backend/.env`, install `backend/requirements.txt`, run `python run_server.py` (Windows `SelectorEventLoop` required for psycopg 3 async mode).
4. **Frontend:** `cd frontend && npm install && npm run dev -- --host 127.0.0.1 --port 5173`.
5. **Health Checks:** `GET /api/health`, `GET /api/health/checkpoints`, `GET /api/agentic/status`.

## Chapter 24: Testing and Validation
Latest full backend regression run (Phase 10I): **114 passed, 1 benign deprecation warning (Phase 11A)**. Frontend production build: **`npm run build` succeeded in `738 ms`**. Live browser acceptance at `1440×900` verified Scenario B (`PENDING_APPROVAL`) and Scenario C (`MODIFY → VOHY → separate Execute Diversion → EXECUTED`, `0` console errors, `0` HTTP 4xx/5xx).

## Chapter 25: Limitations and Future Improvements
- Educational prototype — **not** certified operational flight dispatch or collision avoidance software.
- No NOTAM provider, live ILS feed, real-time runway closure feed, or fuel-availability feed (`UNKNOWN`).
- OpenSky live REST and Trino historical credentials are unconfigured.
- No external paid LLM API configured (`deterministic_fallback`).
- Future work: live NOTAM integration, verified ADS-B feed, published airway/SID/STAR routing, and RBAC authentication.

## Chapter 26: Conclusion
SkyGuard demonstrates an end-to-end, auditable, human-in-the-loop aviation decision-support architecture combining deterministic aviation physics, global OurAirports reference intelligence, live AviationWeather.gov and RainViewer visualization, universal aircraft specification lookup, LangGraph parallel orchestration, and durable PostgreSQL 16 checkpointing.

---

## Glossary & Acronyms
- **AGL / MSL:** Above Ground Level / Mean Sea Level
- **AIRMET / ISIGMET / SIGMET:** Aviation weather advisories for hazardous phenomena
- **HITL:** Human-in-the-Loop
- **IATA / ICAO:** 3-letter / 4-letter airport identifiers
- **ILS:** Instrument Landing System
- **METAR / TAF:** Aviation routine weather observation / Terminal Aerodrome Forecast
- **MTOW / MLW:** Maximum Takeoff / Landing Weight
- **NM / kt:** Nautical Mile / Knot
- **NOTAM:** Notice to Air Missions
- **WAL:** Write-Ahead Logging (SQLite concurrency mode)
