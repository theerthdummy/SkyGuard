"""Phase 10H.1 tests for checkpoint diagnostics & fail-closed configuration."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.agentic.checkpointer import PostgresCheckpointerProvider
from app.agentic.postgres_pool import PostgresPoolManager
from app.main import app

client = TestClient(app)


def test_checkpoint_health_endpoint_exposes_no_secrets() -> None:
    resp = client.get("/api/health/checkpoints")
    assert resp.status_code == 200
    body = resp.json()
    assert "provider" in body
    assert "durable" in body
    assert "pool" in body
    # Never expose credentials or raw DSN
    dump = str(body).lower()
    assert "password" not in dump
    assert "postgresql://" not in dump


def test_postgres_provider_never_falls_back_when_uninitialized() -> None:
    mgr = PostgresPoolManager("postgresql://u:p@127.0.0.1:59999/nope", timeout=1.0)
    provider = PostgresCheckpointerProvider(mgr)
    with pytest.raises(RuntimeError):
        provider.get_checkpointer()


def test_postgres_status_reports_unhealthy_when_pool_closed() -> None:
    mgr = PostgresPoolManager("postgresql://u:p@127.0.0.1:59999/nope", timeout=1.0)
    provider = PostgresCheckpointerProvider(mgr)
    st = asyncio.run(provider.check_status())
    assert st["healthy"] is False
    assert st["durable"] is True
    assert st["available"] is False
    assert "password" not in str(st).lower()
