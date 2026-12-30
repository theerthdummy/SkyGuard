"""Phase 1F WebSocket endpoint for live authoritative simulation updates."""

import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.routes.simulations import manager as sim_manager

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websocket"])


class SimulationConnectionManager:
    """Manages simulation-specific WebSocket subscriptions and cleanup."""

    def __init__(self) -> None:
        self._rooms: dict[str, set[WebSocket]] = {}

    async def connect(self, simulation_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._rooms.setdefault(simulation_id, set()).add(websocket)
        logger.info("WS connected for simulation %s (clients=%d)", simulation_id, len(self._rooms[simulation_id]))

    def disconnect(self, simulation_id: str, websocket: WebSocket) -> None:
        room = self._rooms.get(simulation_id)
        if not room:
            return
        room.discard(websocket)
        if not room:
            self._rooms.pop(simulation_id, None)

    def client_count(self, simulation_id: str) -> int:
        return len(self._rooms.get(simulation_id, ()))

    async def broadcast(self, simulation_id: str, payload: dict) -> None:
        room = list(self._rooms.get(simulation_id, ()))
        dead: list[WebSocket] = []
        for ws in room:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(simulation_id, ws)


ws_manager = SimulationConnectionManager()


def _build_ws_payload(simulation_id: str) -> dict | None:
    inst = sim_manager.get(simulation_id)
    if inst is None:
        return None
    snap = inst.snapshot()
    return {
        "type": "simulation_update",
        "simulation_id": snap.simulation_id,
        "status": snap.status.value,
        "speed_multiplier": snap.speed_multiplier,
        "sim_elapsed_seconds": snap.sim_elapsed_seconds,
        "simulation": snap.model_dump(mode="json"),
        "events": [e.model_dump(mode="json") for e in inst.events[-50:]],
        "last_updated": datetime.now(tz=timezone.utc).isoformat(),
    }


@router.websocket("/ws/simulations/{simulation_id}")
async def simulation_websocket(websocket: WebSocket, simulation_id: str) -> None:
    """Stream live authoritative simulation state and events to subscribed clients."""
    inst = sim_manager.get(simulation_id)
    if inst is None:
        await websocket.close(code=4004, reason="Simulation not found")
        return

    await ws_manager.connect(simulation_id, websocket)
    try:
        # Send immediate initial snapshot
        initial = _build_ws_payload(simulation_id)
        if initial is not None:
            await websocket.send_json(initial)

        last_sent_sig: tuple | None = None
        while True:
            # Handle optional incoming client messages (ping/keepalive) non-blockingly
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.5)
                if msg.strip().lower() == "ping":
                    await websocket.send_json({"type": "pong"})
            except asyncio.TimeoutError:
                pass

            payload = _build_ws_payload(simulation_id)
            if payload is None:
                await websocket.close(code=4004, reason="Simulation removed")
                break

            sim_data = payload["simulation"]
            sig = (
                payload["status"],
                payload["speed_multiplier"],
                round(payload["sim_elapsed_seconds"], 1),
                len(payload["events"]),
                tuple(
                    (a["aircraft_id"], a["latitude"], a["longitude"], a["fuel_remaining_kg"], a["flight_phase"])
                    for a in sim_data["aircraft"]
                ),
            )
            if sig != last_sent_sig:
                last_sent_sig = sig
                await websocket.send_json(payload)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("WS closed for %s: %s", simulation_id, exc)
    finally:
        ws_manager.disconnect(simulation_id, websocket)
