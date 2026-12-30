# SkyGuard Documentation Source Notes

- **Generated:** 2026-12-30
- **Total FastAPI route modules inspected:** 22
- **Total route decorators extracted directly from source:** 167
- **SQLite WAL databases inspected directly via `sqlite3`:** 11
- **Editable Mermaid diagrams created:** 14 in `docs/SKYGUARD_ARCHITECTURE_DIAGRAMS/`
- **Verified real screenshots copied:** 10 PNGs in `docs/SKYGUARD_DOCUMENTATION_ASSETS/`
- **Backend test baseline:** 114 passed, 1 benign Starlette `HTTP_422_UNPROCESSABLE_ENTITY` warning (`pytest -v`, Phase 11A).
- **Frontend build baseline:** `npm run build` succeeded in 738 ms.

## Unverified / Unconfigured External Integrations
- PostgreSQL 16.16 (`skyguard-postgres`, `127.0.0.1:5432`, volume `skyguard_postgres_data`) verified live in Phase 10K.1 (`checkpoints: 38 -> 82`, `wf-10k1-1fa4fda5` 3-process restart + container restart + pool reconnect).
- No NOTAM provider, live ILS feed, real-time runway closure feed, or airport fuel-availability feed is configured; these strictly remain `UNKNOWN`.
- OpenSky REST live traffic and Trino historical credentials are not configured in this environment.
- No external paid LLM API is configured; decision-support/interpreter modules explicitly disclose `deterministic_fallback`.
