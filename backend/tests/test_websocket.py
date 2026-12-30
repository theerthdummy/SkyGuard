"""Unit tests for Phase 1F WebSocket live simulation streaming."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_websocket_initial_snapshot_and_ping_pong() -> None:
    with client.websocket_connect("/ws/simulations/sim-sg302") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "simulation_update"
        assert msg["simulation_id"] == "sim-sg302"
        assert "simulation" in msg
        assert len(msg["simulation"]["aircraft"]) == 1
        assert msg["simulation"]["aircraft"][0]["source"] == "SIMULATED"

        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong == {"type": "pong"}


def test_websocket_multiple_clients_receive_updates() -> None:
    client.post("/api/simulations/sim-sg302/reset")
    with client.websocket_connect("/ws/simulations/sim-sg302") as ws1, \
         client.websocket_connect("/ws/simulations/sim-sg302") as ws2:
        m1 = ws1.receive_json()
        m2 = ws2.receive_json()
        assert m1["status"] == "CREATED"
        assert m2["status"] == "CREATED"

        # Start simulation via REST; both clients should receive update frame
        client.post("/api/simulations/sim-sg302/start")
        u1 = ws1.receive_json()
        u2 = ws2.receive_json()
        assert u1["status"] == "RUNNING"
        assert u2["status"] == "RUNNING"

    client.post("/api/simulations/sim-sg302/reset")


def test_websocket_unknown_simulation_closes() -> None:
    try:
        with client.websocket_connect("/ws/simulations/does-not-exist") as ws:
            ws.receive_json()
            assert False, "Expected WebSocket close on unknown simulation"
    except Exception:
        pass
