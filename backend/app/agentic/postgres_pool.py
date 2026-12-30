"""Async psycopg 3 connection pool manager for LangGraph PostgreSQL checkpointing."""

from __future__ import annotations

import logging
from typing import Any

from psycopg_pool import AsyncConnectionPool

logger = logging.getLogger(__name__)


class PostgresPoolManager:
    """Manages AsyncConnectionPool lifecycle without creating separate event loops."""

    def __init__(
        self,
        conninfo: str,
        *,
        min_size: int = 1,
        max_size: int = 5,
        timeout: float = 5.0,
    ) -> None:
        self._conninfo = conninfo
        self.min_size = min_size
        self.max_size = max_size
        self.timeout = timeout
        self._pool: AsyncConnectionPool | None = None
        self._last_error: str | None = None

    @property
    def pool(self) -> AsyncConnectionPool | None:
        return self._pool

    @property
    def is_open(self) -> bool:
        return self._pool is not None and not self._pool.closed

    @property
    def last_error(self) -> str | None:
        return self._last_error

    async def open(self) -> AsyncConnectionPool:
        """Open the async pool and verify database readiness."""
        if self._pool is not None and not self._pool.closed:
            return self._pool

        pool = AsyncConnectionPool(
            conninfo=self._conninfo,
            min_size=self.min_size,
            max_size=self.max_size,
            timeout=self.timeout,
            open=False,
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
                "connect_timeout": max(1, int(self.timeout)),
            },
        )
        try:
            await pool.open(wait=True, timeout=self.timeout)
            async with pool.connection(timeout=self.timeout) as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT 1")
                    await cur.fetchone()
            self._pool = pool
            self._last_error = None
            logger.info(
                "PostgreSQL checkpoint pool ready (min=%d, max=%d)",
                self.min_size,
                self.max_size,
            )
            return pool
        except Exception as exc:
            self._last_error = type(exc).__name__
            try:
                await pool.close()
            except Exception:
                pass
            raise RuntimeError(
                f"PostgreSQL checkpoint database unavailable ({type(exc).__name__})."
            ) from exc

    async def check_health(self) -> tuple[bool, str | None]:
        """Verify live connectivity without exposing credentials."""
        if not self.is_open or self._pool is None:
            return False, self._last_error or "pool_closed"
        try:
            async with self._pool.connection(timeout=self.timeout) as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT 1")
                    row = await cur.fetchone()
            if row and row[0] == 1:
                self._last_error = None
                return True, None
            return False, "unexpected_health_response"
        except Exception as exc:
            self._last_error = type(exc).__name__
            return False, self._last_error

    async def close(self) -> None:
        if self._pool is not None:
            try:
                await self._pool.close()
                logger.info("PostgreSQL checkpoint pool closed.")
            finally:
                self._pool = None

    def pool_config_summary(self) -> dict[str, Any]:
        return {
            "min_size": self.min_size,
            "max_size": self.max_size,
            "timeout_seconds": self.timeout,
            "open": self.is_open,
        }
