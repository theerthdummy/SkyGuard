"""Tests for the SkyGuard health check endpoint."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_200() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200


def test_health_response_payload() -> None:
    response = client.get("/api/health")
    data = response.json()

    assert data["status"] == "healthy"
    assert data["application"] == "SkyGuard"
    assert data["version"] == "0.1.0"
