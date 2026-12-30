"""Core assessment & tactical action generator for Phase 10J recoverable conditions."""

from __future__ import annotations

import uuid
from typing import Any

from app.aviation.geo import great_circle_distance_nm
from app.conditions.recovery.recovery_catalog import get_recoverable_entry
from app.conditions.recovery.recovery_models import (
    AffectedAircraftInfo,
    CorrectiveActionType,
    ProposedCorrectiveAction,
    RecoverableFailureId,
)
from app.conditions.recovery.recovery_validator import validate_corrective_action

AWARENESS_RADIUS_NM = 60.0


def build_subsystem_state(failure_id: RecoverableFailureId) -> dict[str, Any]:
    """Return initial simulated subsystem degradation flags (strictly isolated)."""
    base = {
        "transponder_status": "OPERATIONAL",
        "tcas_status": "OPERATIONAL",
        "gnss_status": "OPERATIONAL",
        "position_reliable": True,
        "radio_status": "OPERATIONAL",
        "altitude_sensor_status": "OPERATIONAL",
        "altitude_reliable": True,
        "onboard_weather_radar_status": "OPERATIONAL",
        "surveillance_confidence": "HIGH",
    }
    if failure_id == RecoverableFailureId.TRANSPONDER_FAILURE_AIRBORNE:
        base["transponder_status"] = "FAILED"
        base["surveillance_confidence"] = "LOW"
    elif failure_id == RecoverableFailureId.TCAS_FAILURE_AIRBORNE:
        base["tcas_status"] = "FAILED"
        base["surveillance_confidence"] = "DEGRADED_TA_RA_LOST"
    elif failure_id == RecoverableFailureId.GNSS_DEGRADATION_AIRBORNE:
        base["gnss_status"] = "DEGRADED"
        base["position_reliable"] = False
    elif failure_id == RecoverableFailureId.RADIO_COMMUNICATION_FAILURE_AIRBORNE:
        base["radio_status"] = "UNAVAILABLE"
    elif failure_id == RecoverableFailureId.ALTITUDE_SENSOR_DISAGREEMENT_AIRBORNE:
        base["altitude_sensor_status"] = "DISAGREEMENT"
        base["altitude_reliable"] = False
    elif failure_id == RecoverableFailureId.WEATHER_RADAR_FAILURE_AIRBORNE:
        base["onboard_weather_radar_status"] = "FAILED"
    return base


def identify_nearby_traffic(
    subject: dict[str, Any],
    other_aircraft: list[dict[str, Any]],
    radius_nm: float = AWARENESS_RADIUS_NM,
) -> list[AffectedAircraftInfo]:
    lat = subject.get("latitude")
    lon = subject.get("longitude")
    alt = subject.get("altitude_ft") or 0.0
    if lat is None or lon is None:
        return []
    out: list[AffectedAircraftInfo] = []
    for o in other_aircraft:
        if o.get("aircraft_id") == subject.get("aircraft_id"):
            continue
        olat = o.get("latitude")
        olon = o.get("longitude")
        if olat is None or olon is None:
            continue
        d_nm = great_circle_distance_nm(float(lat), float(lon), float(olat), float(olon))
        if d_nm <= radius_nm:
            vdiff = abs(float(alt) - float(o.get("altitude_ft") or 0.0))
            out.append(
                AffectedAircraftInfo(
                    aircraft_id=str(o.get("aircraft_id")),
                    callsign=str(o.get("callsign") or o.get("aircraft_id")),
                    distance_nm=round(d_nm, 2),
                    vertical_diff_ft=round(vdiff, 0),
                    awareness_impact=(
                        "PROXIMITY_AWARENESS_DEGRADED"
                        if d_nm < 15.0
                        else "MONITORING_ONLY"
                    ),
                )
            )
    return sorted(out, key=lambda x: x.distance_nm)


def generate_proposed_actions(
    *,
    failure_id: RecoverableFailureId,
    aircraft_id: str,
    current_state: dict[str, Any],
    subsystem_state: dict[str, Any],
    nearby_dicts: list[dict[str, Any]],
) -> list[ProposedCorrectiveAction]:
    """Generate validated SIMULATED tactical resolution options for dispatcher review."""
    entry = get_recoverable_entry(failure_id)
    cur_hdg = float(current_state.get("heading_deg") or 0.0)
    cur_alt = float(current_state.get("altitude_ft") or 20000.0)
    actions: list[ProposedCorrectiveAction] = []

    for act_type in entry.resolution_options:
        if act_type == CorrectiveActionType.RESTORE_SYSTEM:
            proposed = {"subsystem_restored": entry.subsystem}
            reason = f"Simulate restoration/reset of {entry.subsystem} subsystem."
            uncertainty = "Simulated recovery only; real aircraft troubleshooting follows AFM/QRH."
        elif act_type == CorrectiveActionType.ADJUST_HEADING:
            new_hdg = round((cur_hdg + 20.0) % 360.0, 1)
            proposed = {"heading_deg": new_hdg}
            reason = f"SIMULATED +20° lateral offset ({cur_hdg:.1f}° → {new_hdg:.1f}°)."
            uncertainty = "Illustrative heading adjustment — not an ATC vector or certified RA."
        elif act_type == CorrectiveActionType.ADJUST_ALTITUDE:
            new_alt = min(41000.0, max(5000.0, cur_alt + 2000.0))
            proposed = {"altitude_ft": new_alt}
            reason = f"SIMULATED altitude step ({cur_alt:.0f} ft → {new_alt:.0f} ft)."
            uncertainty = "Requires reliable altitude sensor agreement before execution."
        elif act_type == CorrectiveActionType.REASSESS_ROUTE:
            proposed = {"navigation_source": "ALTERNATE_SIM_NAV_AND_EXTERNAL_WX"}
            reason = "Reassess route using alternate simulated nav source & external weather feeds."
            uncertainty = "External weather does not replace onboard convective radar returns."
        else:
            proposed = {"hold": True, "heading_deg": cur_hdg, "altitude_ft": cur_alt}
            reason = "Maintain current simulated trajectory while monitoring condition."
            uncertainty = "No automated maneuver applied."

        val = validate_corrective_action(
            action_type=act_type,
            current_state=current_state,
            proposed_state=proposed,
            subsystem_state=subsystem_state,
            nearby_aircraft=nearby_dicts,
            stale=False,
        )
        actions.append(
            ProposedCorrectiveAction(
                action_id=f"ract-{uuid.uuid4().hex[:8]}",
                action_type=act_type,
                aircraft_id=aircraft_id,
                current_state={
                    "latitude": current_state.get("latitude"),
                    "longitude": current_state.get("longitude"),
                    "altitude_ft": current_state.get("altitude_ft"),
                    "heading_deg": current_state.get("heading_deg"),
                    "groundspeed_kts": current_state.get("groundspeed_kts"),
                },
                proposed_state=proposed,
                reason=reason,
                data_used=["simulated_telemetry", f"subsystem:{entry.subsystem}"],
                confidence="MEDIUM" if val.valid else "LOW",
                uncertainty_note=uncertainty,
                validation=val,
                requires_dispatcher_approval=True,
                data_origin="SIMULATED",
            )
        )
    return actions
