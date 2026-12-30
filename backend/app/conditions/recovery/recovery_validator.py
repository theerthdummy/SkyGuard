"""Deterministic safety validator for Phase 10J simulated corrective actions."""

from __future__ import annotations

from typing import Any

from app.aviation.geo import great_circle_distance_nm
from app.conditions.recovery.recovery_models import (
    CorrectiveActionType,
    ValidationResult,
)

# Illustrative simulation screening thresholds matching SafetyEngine educational rules
SIM_CONFLICT_HORIZONTAL_NM = 5.0
SIM_CONFLICT_VERTICAL_FT = 1000.0


def validate_corrective_action(
    *,
    action_type: CorrectiveActionType,
    current_state: dict[str, Any],
    proposed_state: dict[str, Any],
    subsystem_state: dict[str, Any],
    nearby_aircraft: list[dict[str, Any]] | None = None,
    stale: bool = False,
) -> ValidationResult:
    """Validate a proposed simulated maneuver before execution.

    Rejects execution if state is stale, position/altitude is unreliable where
    required, required parameters are missing, or a simulated conflict exists.
    """
    passed: list[str] = []
    reasons: list[str] = []

    if stale:
        reasons.append("Aircraft state is stale; refresh telemetry before maneuvering.")
    else:
        passed.append("Aircraft state freshness OK.")

    lat = current_state.get("latitude")
    lon = current_state.get("longitude")
    pos_reliable = subsystem_state.get("position_reliable", True)
    alt_reliable = subsystem_state.get("altitude_reliable", True)

    if action_type in (
        CorrectiveActionType.ADJUST_HEADING,
        CorrectiveActionType.REASSESS_ROUTE,
    ):
        if lat is None or lon is None:
            reasons.append("Current position missing; cannot validate lateral maneuver.")
        elif not pos_reliable:
            reasons.append("Position data marked unreliable (GNSS degraded); lateral maneuver blocked.")
        else:
            passed.append("Position available and reliable.")

    if action_type == CorrectiveActionType.ADJUST_HEADING:
        hdg = proposed_state.get("heading_deg")
        if hdg is None or not (0.0 <= float(hdg) < 360.0):
            reasons.append("Valid target heading_deg (0–359.9) is required.")
        else:
            passed.append(f"Target heading {hdg}° within bounds.")

    if action_type == CorrectiveActionType.ADJUST_ALTITUDE:
        if not alt_reliable:
            reasons.append(
                "Altitude sensor data is unreliable (disagreement active); "
                "altitude-dependent maneuver strictly blocked."
            )
        else:
            passed.append("Altitude sensors agree / reliable.")
        alt = proposed_state.get("altitude_ft")
        if alt is None or not (1000.0 <= float(alt) <= 50000.0):
            reasons.append("Valid target altitude_ft (1000–50000 ft) is required.")
        else:
            passed.append(f"Target altitude {alt} ft within simulation envelope.")

    # Screen proposed altitude/position against nearby aircraft in simulation
    if (
        action_type in (CorrectiveActionType.ADJUST_ALTITUDE, CorrectiveActionType.ADJUST_HEADING)
        and nearby_aircraft
        and lat is not None
        and lon is not None
    ):
        target_alt = float(proposed_state.get("altitude_ft", current_state.get("altitude_ft") or 0.0))
        conflict_found = None
        for other in nearby_aircraft:
            olat = other.get("latitude")
            olon = other.get("longitude")
            oalt = other.get("altitude_ft")
            if olat is None or olon is None or oalt is None:
                continue
            h_nm = great_circle_distance_nm(float(lat), float(lon), float(olat), float(olon))
            v_ft = abs(target_alt - float(oalt))
            if h_nm < SIM_CONFLICT_HORIZONTAL_NM and v_ft < SIM_CONFLICT_VERTICAL_FT:
                conflict_found = (other.get("aircraft_id") or "UNKNOWN", round(h_nm, 2), round(v_ft, 0))
                break
        if conflict_found is not None:
            reasons.append(
                f"Simulated conflict detected with {conflict_found[0]} "
                f"({conflict_found[1]} NM / {conflict_found[2]} ft)."
            )
        else:
            passed.append("No simulated traffic conflict detected in screening check.")

    if action_type == CorrectiveActionType.RESTORE_SYSTEM:
        passed.append("System restoration action eligible (SIMULATED).")

    if action_type == CorrectiveActionType.HOLD_TRAJECTORY:
        passed.append("Hold trajectory preserves current heading/altitude (SIMULATED).")

    return ValidationResult(
        valid=len(reasons) == 0,
        checks_passed=passed,
        rejection_reasons=reasons,
    )
