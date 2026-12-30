# SkyGuard Phase 10H.2 — Native LangGraph Human-in-the-Loop Interrupt

> **Status:** Durable `interrupt()` pause & read-only inspection APIs implemented. **Approval submission, graph resumption (`Command(resume=...)`), alternate modification, rejection, and route execution are intentionally deferred to Phase 10H.3.**

## 1. Graph Topology
```text
START → monitor_node → triage_router
  ├── (nominal / non-qualifying / stale) → END
  └── (qualifying) → [weather_notam_agent ‖ alternate_planner_agent]
                         → merge_investigation_results
                         → human_approval_gate [native interrupt()]
                         → END (reached only after future Phase 10H.3 resume)
```

## 2. Native Interrupt Mechanics
- Inside `SupervisorNodes.human_approval_gate` (`backend/app/agentic/nodes.py`), LangGraph's native `interrupt(review_request)` persists the full graph state into the configured checkpointer (`AsyncPostgresSaver` in PostgreSQL 16, or `MemorySaver` in unit tests) and immediately halts execution.
- The workflow status is reported as **`PENDING_APPROVAL`** (never `COMPLETED`).
- No route change or aircraft state mutation occurs.

### Interrupt Payload Fields
Contains workflow/event identity (`workflow_id`, `source_event_id`, `aircraft_id`, `callsign`, `simulation_run_id`), route (`origin`, `destination`), current `aircraft_state` & `fuel_state`, trigger details (`trigger_category`, `trigger_severity`, `trigger_explanation`), `data_origin`, `weather_findings`, `alternate_candidates` (with suitability, score, advantages, risks, runway/fuel/weather status), `recommended_alternate`, `unknown_or_unavailable` (explicitly preserving NOTAM, ILS, real-time runway, and fuel service unknowns), `provenance`, `timestamps`, `errors`, and an explicit decision-support warning.

## 3. Thread Identity & Checkpoint Persistence
- Each workflow receives a unique, stable `thread_id` (passed as `config={"configurable": {"thread_id": thread_id}}`).
- Retrieving a pending workflow calls `await self.graph.aget_state(config)` using the **same** `thread_id` — reading directly from PostgreSQL even after a backend process restart.
- Production does not silently fall back to `MemorySaver`.

## 4. Read-Only API Endpoints (`backend/app/api/routes/agentic.py`)
| Method | Path | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/agentic/status` | Service & checkpointer summary (no secrets) | `200` |
| `GET` | `/api/agentic/workflows` | List tracked workflow summaries | `200` |
| `GET` | `/api/agentic/workflows/{thread_id}` | Full workflow state from checkpointer | `200`, `404`, `503` |
| `GET` | `/api/agentic/workflows/{thread_id}/approval` | Pending native interrupt payload only | `200`, `404`, `409`, `503` |

## 5. Failure Handling & Safety
- Duplicate `source_event_id` returns `END_DUPLICATE` without creating a second approval workflow.
- Stale `simulation_run_id` returns `END_REJECTED_STALE` (`workflow_status = "STALE"`) and exits before investigation/interrupt.
- Unexpected exceptions are captured as `FAILED` without blocking or corrupting the simulation loop.
- Existing `SafetyEngine.on_event_created`, Phase 5 dispatch workflow, and Phase 9 diversion workflows remain unchanged.

## 6. Deferred to Phase 10H.3
- Approval submission (`APPROVED` / `REJECTED` / `MODIFICATION_REQUESTED`) and `Command(resume=...)`.
- Post-approval route execution & `run_id` re-verification.
- React UI integration.
- Production cutover of `SafetyEngine.on_event_created`.
