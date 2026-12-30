"""Thread-safe lifecycle service for Phase 10J In-Flight Recoverable Conditions."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from app.conditions.recovery.recovery_catalog import get_recoverable_entry
from app.conditions.recovery.recovery_engine import (
    build_subsystem_state,
    generate_proposed_actions,
    identify_nearby_traffic,
)
from app.conditions.recovery.recovery_models import (
    CorrectiveActionType,
    RecoverableCondition,
    RecoverableFailureId,
    RecoveryAuditEntry,
    RecoveryLifecycleStatus,
)
from app.conditions.recovery.recovery_validator import validate_corrective_action
from app.models.safety import RiskLevel, SafetyEvent, SafetyEventStatus


class RecoveryNotFoundError(LookupError):
    pass


class RecoveryConflictError(ValueError):
    pass


class RecoveryService:
    """Manages recoverable failure injection, validation, approval, execution & escalation."""

    def __init__(self, safety_engine: Any = None) -> None:
        self._lock = threading.Lock()
        self._conditions: dict[str, RecoverableCondition] = {}
        self._safety_engine = safety_engine

    def _audit(
        self,
        cond: RecoverableCondition,
        actor: str,
        action: str,
        resulting: RecoveryLifecycleStatus,
        detail: str | None = None,
    ) -> None:
        prev = cond.status.value
        cond.status = resulting
        cond.updated_at = datetime.now(tz=timezone.utc)
        cond.history.append(
            RecoveryAuditEntry(
                audit_id=f"raud-{uuid.uuid4().hex[:10]}",
                condition_id=cond.condition_id,
                actor=actor,
                action=action,
                previous_status=prev,
                resulting_status=resulting.value,
                detail=detail,
            )
        )

    def inject(
        self,
        sim_manager: Any,
        simulation_id: str,
        aircraft_id: str,
        failure_id: RecoverableFailureId,
    ) -> RecoverableCondition:
        inst = sim_manager.get(simulation_id)
        if inst is None:
            raise RecoveryNotFoundError(f"Simulation '{simulation_id}' not found.")
        ac = inst.aircraft.get(aircraft_id)
        if ac is None:
            raise RecoveryNotFoundError(f"Aircraft '{aircraft_id}' not found in '{simulation_id}'.")

        entry = get_recoverable_entry(failure_id)
        sub_state = build_subsystem_state(failure_id)
        cur_state = {
            "aircraft_id": ac.aircraft_id,
            "callsign": ac.callsign,
            "latitude": ac.latitude,
            "longitude": ac.longitude,
            "altitude_ft": ac.altitude_ft,
            "heading_deg": ac.heading_deg,
            "groundspeed_kts": ac.groundspeed_kts,
        }
        other_dicts = [
            {
                "aircraft_id": o.aircraft_id,
                "callsign": o.callsign,
                "latitude": o.latitude,
                "longitude": o.longitude,
                "altitude_ft": o.altitude_ft,
            }
            for o in inst.aircraft.values()
            if o.aircraft_id != ac.aircraft_id
        ]
        nearby = identify_nearby_traffic(cur_state, other_dicts)
        proposed = generate_proposed_actions(
            failure_id=failure_id,
            aircraft_id=ac.aircraft_id,
            current_state=cur_state,
            subsystem_state=sub_state,
            nearby_dicts=other_dicts,
        )

        cond_id = f"rec-{uuid.uuid4().hex[:10]}"
        cond = RecoverableCondition(
            condition_id=cond_id,
            simulation_id=simulation_id,
            simulation_run_id=inst.run_id,
            aircraft_id=ac.aircraft_id,
            callsign=ac.callsign,
            failure_id=failure_id,
            severity=entry.severity,
            subsystem=entry.subsystem,
            status=RecoveryLifecycleStatus.DETECTED,
            triggers_emergency_diversion=False,
            subsystem_state=sub_state,
            impact_summary=f"{entry.display_name}: {entry.simulation_effects[0]}",
            available_data={
                "position_available": ac.latitude is not None and ac.longitude is not None,
                "position_reliable": sub_state["position_reliable"],
                "altitude_reliable": sub_state["altitude_reliable"],
                "external_weather_distinct": True,
                "nearby_traffic_count": len(nearby),
            },
            nearby_traffic=nearby,
            proposed_actions=proposed,
        )
        self._audit(cond, "SYSTEM", "DETECTED", RecoveryLifecycleStatus.ASSESSED, entry.description)
        self._audit(
            cond,
            "SYSTEM",
            "ACTIONS_PROPOSED",
            RecoveryLifecycleStatus.CORRECTIVE_ACTION_PROPOSED,
            f"Generated {len(proposed)} simulated option(s); no automatic diversion triggered.",
        )

        # Record non-diverting informational/caution event in SafetyEngine (never triggers diversion!)
        if self._safety_engine is not None and hasattr(self._safety_engine, "_events"):
            ev_id = f"rsev-{uuid.uuid4().hex[:8]}"
            sev = RiskLevel.MODERATE if entry.severity in ("MODERATE", "HIGH") else RiskLevel.LOW
            with self._safety_engine._lock:
                self._safety_engine._events[ev_id] = SafetyEvent(
                    event_id=ev_id,
                    aircraft_id=ac.aircraft_id,
                    simulation_id=simulation_id,
                    event_type=entry.safety_event_type,
                    severity=sev,
                    description=f"[IN_FLIGHT_RECOVERABLE] {entry.display_name} — no automatic diversion.",
                    status=SafetyEventStatus.OPEN,
                    source="SIMULATED",
                )

        with self._lock:
            self._conditions[cond_id] = cond
        return cond

    def request_resolution(self, condition_id: str) -> RecoverableCondition:
        with self._lock:
            cond = self._conditions.get(condition_id)
            if cond is None:
                raise RecoveryNotFoundError(f"Recoverable condition '{condition_id}' not found.")
            if cond.status in (RecoveryLifecycleStatus.RESOLVED, RecoveryLifecycleStatus.ESCALATED):
                raise RecoveryConflictError(f"Condition '{condition_id}' is already {cond.status.value}.")
            self._audit(
                cond,
                "SYSTEM",
                "REQUEST_RESOLUTION",
                RecoveryLifecycleStatus.AWAITING_APPROVAL,
                "Awaiting dispatcher approval for simulated corrective action.",
            )
            return cond

    def approve_action(
        self,
        condition_id: str,
        action_id: str | None,
        actor: str,
        reason: str | None = None,
    ) -> RecoverableCondition:
        with self._lock:
            cond = self._conditions.get(condition_id)
            if cond is None:
                raise RecoveryNotFoundError(f"Recoverable condition '{condition_id}' not found.")
            if cond.status not in (
                RecoveryLifecycleStatus.CORRECTIVE_ACTION_PROPOSED,
                RecoveryLifecycleStatus.AWAITING_APPROVAL,
            ):
                raise RecoveryConflictError(f"Cannot approve condition in status '{cond.status.value}'.")
            chosen = next(
                (a for a in cond.proposed_actions if a.action_id == action_id),
                cond.proposed_actions[0] if (action_id is None and cond.proposed_actions) else None,
            )
            if chosen is None:
                raise RecoveryConflictError("Selected corrective action does not belong to this condition.")
            cond.selected_action_id = chosen.action_id
            cond.approval_actor = actor
            cond.approval_reason = reason or f"Approved simulated {chosen.action_type.value}."
            self._audit(
                cond,
                actor,
                "APPROVE",
                RecoveryLifecycleStatus.APPROVED,
                f"{chosen.action_type.value}: {cond.approval_reason}",
            )
            return cond

    def reject_action(
        self,
        condition_id: str,
        actor: str,
        reason: str | None = None,
    ) -> RecoverableCondition:
        if not (reason or "").strip():
            raise RecoveryConflictError("Rejection requires a non-empty reason.")
        with self._lock:
            cond = self._conditions.get(condition_id)
            if cond is None:
                raise RecoveryNotFoundError(f"Recoverable condition '{condition_id}' not found.")
            if cond.status in (RecoveryLifecycleStatus.RESOLVED, RecoveryLifecycleStatus.ESCALATED):
                raise RecoveryConflictError(f"Condition '{condition_id}' is already {cond.status.value}.")
            self._audit(cond, actor, "REJECT", RecoveryLifecycleStatus.REJECTED, reason.strip())
            return cond

    def execute_action(
        self,
        condition_id: str,
        sim_manager: Any,
        actor: str = "operator-local-demo",
    ) -> RecoverableCondition:
        with self._lock:
            cond = self._conditions.get(condition_id)
            if cond is None:
                raise RecoveryNotFoundError(f"Recoverable condition '{condition_id}' not found.")
            if cond.status != RecoveryLifecycleStatus.APPROVED:
                raise RecoveryConflictError(
                    f"Only APPROVED corrective actions may execute (current: {cond.status.value})."
                )
            chosen = next(
                (a for a in cond.proposed_actions if a.action_id == cond.selected_action_id),
                None,
            )
            if chosen is None:
                raise RecoveryConflictError("No approved action selected.")

            inst = sim_manager.get(cond.simulation_id)
            if inst is None or cond.aircraft_id not in inst.aircraft:
                self._audit(
                    cond,
                    actor,
                    "EXECUTE_FAILED",
                    RecoveryLifecycleStatus.ACTION_FAILED,
                    "Simulation or aircraft no longer available.",
                )
                return cond

            stale = bool(cond.simulation_run_id and inst.run_id != cond.simulation_run_id)
            ac = inst.aircraft[cond.aircraft_id]
            cur_state = {
                "latitude": ac.latitude,
                "longitude": ac.longitude,
                "altitude_ft": ac.altitude_ft,
                "heading_deg": ac.heading_deg,
            }
            others = [
                {
                    "aircraft_id": o.aircraft_id,
                    "latitude": o.latitude,
                    "longitude": o.longitude,
                    "altitude_ft": o.altitude_ft,
                }
                for o in inst.aircraft.values()
                if o.aircraft_id != ac.aircraft_id
            ]
            val = validate_corrective_action(
                action_type=chosen.action_type,
                current_state=cur_state,
                proposed_state=chosen.proposed_state,
                subsystem_state=cond.subsystem_state,
                nearby_aircraft=others,
                stale=stale,
            )
            if not val.valid:
                self._audit(
                    cond,
                    actor,
                    "EXECUTE_REJECTED",
                    RecoveryLifecycleStatus.ACTION_FAILED,
                    "; ".join(val.rejection_reasons),
                )
                return cond

            # Apply safe simulated adjustment (never modifies destination / no emergency diversion!)
            if chosen.action_type == CorrectiveActionType.ADJUST_HEADING:
                ac.heading_deg = float(chosen.proposed_state["heading_deg"])
            elif chosen.action_type == CorrectiveActionType.ADJUST_ALTITUDE:
                ac.altitude_ft = float(chosen.proposed_state["altitude_ft"])
            elif chosen.action_type == CorrectiveActionType.RESTORE_SYSTEM:
                cond.subsystem_state[f"{cond.subsystem.lower()}_status"] = "OPERATIONAL"
                if cond.subsystem == "GNSS":
                    cond.subsystem_state["position_reliable"] = True
                if cond.subsystem == "ALTITUDE_SENSOR":
                    cond.subsystem_state["altitude_reliable"] = True
                cond.subsystem_state["surveillance_confidence"] = "HIGH"

            self._audit(
                cond,
                actor,
                "EXECUTED",
                RecoveryLifecycleStatus.EXECUTED,
                f"Executed SIMULATED {chosen.action_type.value}.",
            )
            self._audit(
                cond,
                "SYSTEM",
                "VERIFYING",
                RecoveryLifecycleStatus.VERIFYING,
                "Verifying simulated recovery state.",
            )
            cond.verification_note = f"SIMULATED {chosen.action_type.value} verified; flight continues without diversion."
            self._audit(
                cond,
                "SYSTEM",
                "RESOLVED",
                RecoveryLifecycleStatus.RESOLVED,
                cond.verification_note,
            )
            return cond

    def escalate(
        self,
        condition_id: str,
        actor: str,
        reason: str,
    ) -> RecoverableCondition:
        with self._lock:
            cond = self._conditions.get(condition_id)
            if cond is None:
                raise RecoveryNotFoundError(f"Recoverable condition '{condition_id}' not found.")
            self._audit(cond, actor, "ESCALATED", RecoveryLifecycleStatus.ESCALATED, reason)
            if self._safety_engine is not None and hasattr(self._safety_engine, "_events"):
                ev_id = f"esc-{uuid.uuid4().hex[:8]}"
                ev = SafetyEvent(
                    event_id=ev_id,
                    aircraft_id=cond.aircraft_id,
                    simulation_id=cond.simulation_id,
                    event_type="FUEL_CRITICAL",
                    severity=RiskLevel.CRITICAL,
                    description=f"Escalated from recoverable {cond.failure_id.value}: {reason}",
                    status=SafetyEventStatus.OPEN,
                    source="SIMULATED",
                )
                with self._safety_engine._lock:
                    self._safety_engine._events[ev_id] = ev
                if callable(getattr(self._safety_engine, "on_event_created", None)):
                    self._safety_engine.on_event_created(ev)
            return cond

    def list_conditions(self) -> list[RecoverableCondition]:
        with self._lock:
            return list(self._conditions.values())

    def get(self, condition_id: str) -> RecoverableCondition | None:
        with self._lock:
            return self._conditions.get(condition_id)
