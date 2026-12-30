# SkyGuard Documentation Source Notes

- **Generated:** 2026-12-30
- **Total FastAPI route modules inspected:** 21
- **Total route decorators extracted directly from source:** 152
- **SQLite WAL databases inspected directly via `sqlite3`:** 10
- **Editable Mermaid diagrams created:** 14 in `docs/SKYGUARD_ARCHITECTURE_DIAGRAMS/`
- **Verified real screenshots copied:** 10 PNGs in `docs/SKYGUARD_DOCUMENTATION_ASSETS/`
- **Backend test baseline:** 98 passed, 1 benign Starlette `HTTP_422_UNPROCESSABLE_ENTITY` warning (`pytest -v`, Phase 10I).
- **Frontend build baseline:** `npm run build` succeeded in 866 ms.

## Unverified / Unconfigured External Integrations
- Docker Desktop engine was stopped during the documentation build step; PostgreSQL 16 table names reflect live verification performed during Phases 10H.1–10I.
- No NOTAM provider, live ILS feed, real-time runway closure feed, or airport fuel-availability feed is configured; these strictly remain `UNKNOWN`.
- OpenSky REST live traffic and Trino historical credentials are not configured in this environment.
- No external paid LLM API is configured; decision-support/interpreter modules explicitly disclose `deterministic_fallback`.
