"""FastAPI-friendly singleton wrapper for Phase 9 DiversionService."""

from app.diversion.orchestrator import DiversionService

__all__ = ["DiversionService"]
