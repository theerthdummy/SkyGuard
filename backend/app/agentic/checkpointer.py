"""Checkpointer abstraction for LangGraph (Phase 10H.1 PostgreSQL durable storage)."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

from app.agentic.postgres_pool import PostgresPoolManager

logger = logging.getLogger(__name__)


class CheckpointerProvider(ABC):
    """Abstract provider isolating checkpoint backend lifecycle from graph logic."""

    is_durable: bool = False
    backend_name: str = "abstract"

    @abstractmethod
    def get_checkpointer(self) -> Any:
        """Return a LangGraph-compatible checkpointer instance."""

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.backend_name,
            "durable": self.is_durable,
            "available": True,
            "healthy": True,
            "database_available": False,
            "pool": None,
            "error": None,
        }


class InMemoryCheckpointerProvider(CheckpointerProvider):
    """Non-durable in-memory checkpointer for isolated unit tests only.

    Production configurations MUST NOT silently fall back to this provider.
    """

    is_durable: bool = False
    backend_name: str = "memory_non_durable"

    def __init__(self) -> None:
        self._saver = MemorySaver()

    def get_checkpointer(self) -> MemorySaver:
        return self._saver


class PostgresCheckpointerProvider(CheckpointerProvider):
    """Durable AsyncPostgresSaver checkpointer backed by psycopg 3 AsyncConnectionPool."""

    is_durable: bool = True
    backend_name: str = "postgres_async"

    def __init__(self, pool_manager: PostgresPoolManager) -> None:
        self.pool_manager = pool_manager
        self._saver: Any | None = None
        self._setup_done: bool = False
        self._last_error: str | None = None

    async def initialize(self) -> None:
        """Open connection pool, instantiate AsyncPostgresSaver, and run setup() once."""
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        try:
            pool = await self.pool_manager.open()
            if self._saver is None:
                self._saver = AsyncPostgresSaver(pool)
            if not self._setup_done:
                await self._saver.setup()
                self._setup_done = True
            self._last_error = None
            logger.info("AsyncPostgresSaver checkpoint schema verified.")
        except Exception as exc:
            self._last_error = type(exc).__name__
            raise

    def get_checkpointer(self) -> Any:
        if self._saver is None or not self.pool_manager.is_open:
            raise RuntimeError(
                "PostgresCheckpointerProvider is not initialized or pool is closed."
            )
        return self._saver

    async def close(self) -> None:
        self._saver = None
        self._setup_done = False
        await self.pool_manager.close()

    async def check_status(self) -> dict[str, Any]:
        healthy, err = await self.pool_manager.check_health()
        return {
            "provider": self.backend_name,
            "durable": self.is_durable,
            "available": self._saver is not None and self._setup_done,
            "healthy": healthy,
            "database_available": healthy,
            "schema_initialized": self._setup_done,
            "pool": self.pool_manager.pool_config_summary(),
            "error": err or self._last_error,
        }

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.backend_name,
            "durable": self.is_durable,
            "available": self._saver is not None and self._setup_done,
            "healthy": self.pool_manager.is_open and self._last_error is None,
            "database_available": self.pool_manager.is_open,
            "schema_initialized": self._setup_done,
            "pool": self.pool_manager.pool_config_summary(),
            "error": self._last_error or self.pool_manager.last_error,
        }
