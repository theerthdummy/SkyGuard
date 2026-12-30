"""Health check API routes."""

from fastapi import APIRouter, Request

from app.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict[str, str]:
    """Return basic service health and metadata."""
    return {
        "status": "healthy",
        "application": settings.app_name,
        "version": settings.app_version,
    }


@router.get("/health/checkpoints")
async def checkpoint_health_check(request: Request) -> dict:
    """Return LangGraph durable checkpoint subsystem status without exposing secrets."""
    provider = getattr(request.app.state, "checkpoint_provider", None)
    if provider is not None and hasattr(provider, "check_status"):
        st = await provider.check_status()
        return {
            "enabled": settings.langgraph_checkpoint_enabled,
            "required": settings.langgraph_checkpoint_required,
            **st,
        }
    return {
        "enabled": settings.langgraph_checkpoint_enabled,
        "required": settings.langgraph_checkpoint_required,
        "provider": "disabled" if not settings.langgraph_checkpoint_enabled else "uninitialized",
        "durable": False,
        "available": False,
        "healthy": not settings.langgraph_checkpoint_required,
        "database_available": False,
        "schema_initialized": False,
        "pool": {
            "min_size": settings.langgraph_postgres_pool_min,
            "max_size": settings.langgraph_postgres_pool_max,
            "timeout_seconds": settings.langgraph_postgres_connect_timeout,
            "open": False,
        },
        "error": None if not settings.langgraph_checkpoint_enabled else "not_initialized",
    }
