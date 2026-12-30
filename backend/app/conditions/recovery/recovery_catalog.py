"""Canonical catalog for Phase 10J In-Flight Recoverable Failures."""

from app.conditions.recovery.recovery_models import (
    CorrectiveActionType,
    RecoverableFailureEntry,
    RecoverableFailureId,
)

RECOVERABLE_CATALOG: dict[RecoverableFailureId, RecoverableFailureEntry] = {
    RecoverableFailureId.TRANSPONDER_FAILURE_AIRBORNE: RecoverableFailureEntry(
        failure_id=RecoverableFailureId.TRANSPONDER_FAILURE_AIRBORNE,
        display_name="Transponder Failure (Airborne)",
        description=(
            "Simulated aircraft transponder stops providing reliable identification or "
            "surveillance reporting. Distinct from TCAS failure."
        ),
        severity="MODERATE",
        subsystem="TRANSPONDER",
        safety_event_type="TRANSPONDER_FAILURE_AIRBORNE",
        simulation_effects=[
            "Marks simulated transponder_status as FAILED.",
            "Degrades surveillance confidence to LOW.",
            "Flags nearby traffic awareness impact without commanding all aircraft to maneuver.",
            "Does NOT fail TCAS.",
        ],
        resolution_options=[
            CorrectiveActionType.RESTORE_SYSTEM,
            CorrectiveActionType.ADJUST_HEADING,
            CorrectiveActionType.HOLD_TRAJECTORY,
        ],
    ),
    RecoverableFailureId.TCAS_FAILURE_AIRBORNE: RecoverableFailureEntry(
        failure_id=RecoverableFailureId.TCAS_FAILURE_AIRBORNE,
        display_name="TCAS Failure (Airborne)",
        description=(
            "Simulated Traffic Collision Avoidance System becomes unavailable/degraded. "
            "Distinct from transponder failure."
        ),
        severity="HIGH",
        subsystem="TCAS",
        safety_event_type="TCAS_FAILURE_AIRBORNE",
        simulation_effects=[
            "Marks simulated tcas_status as FAILED.",
            "Removes simulated TA/RA capability and raises traffic conflict uncertainty.",
            "Identifies nearby traffic within screening corridor.",
            "Does NOT fail transponder.",
        ],
        resolution_options=[
            CorrectiveActionType.ADJUST_HEADING,
            CorrectiveActionType.ADJUST_ALTITUDE,
            CorrectiveActionType.HOLD_TRAJECTORY,
            CorrectiveActionType.RESTORE_SYSTEM,
        ],
    ),
    RecoverableFailureId.GNSS_DEGRADATION_AIRBORNE: RecoverableFailureEntry(
        failure_id=RecoverableFailureId.GNSS_DEGRADATION_AIRBORNE,
        display_name="GNSS Degradation (Airborne)",
        description="Simulated satellite navigation accuracy degradation while airborne.",
        severity="MODERATE",
        subsystem="GNSS",
        safety_event_type="GNSS_DEGRADATION_AIRBORNE",
        simulation_effects=[
            "Marks simulated gnss_status as DEGRADED and position_reliable as False.",
            "Flags increased navigation uncertainty.",
        ],
        resolution_options=[
            CorrectiveActionType.REASSESS_ROUTE,
            CorrectiveActionType.RESTORE_SYSTEM,
            CorrectiveActionType.HOLD_TRAJECTORY,
        ],
    ),
    RecoverableFailureId.RADIO_COMMUNICATION_FAILURE_AIRBORNE: RecoverableFailureEntry(
        failure_id=RecoverableFailureId.RADIO_COMMUNICATION_FAILURE_AIRBORNE,
        display_name="Radio Comm Failure (Airborne)",
        description="Simulated intermittent or unavailable radio communication.",
        severity="HIGH",
        subsystem="RADIO",
        safety_event_type="RADIO_COMMUNICATION_FAILURE_AIRBORNE",
        simulation_effects=[
            "Marks simulated radio_status as UNAVAILABLE.",
            "Flags coordination uncertainty without inventing successful ATC communication.",
        ],
        resolution_options=[
            CorrectiveActionType.RESTORE_SYSTEM,
            CorrectiveActionType.HOLD_TRAJECTORY,
        ],
    ),
    RecoverableFailureId.ALTITUDE_SENSOR_DISAGREEMENT_AIRBORNE: RecoverableFailureEntry(
        failure_id=RecoverableFailureId.ALTITUDE_SENSOR_DISAGREEMENT_AIRBORNE,
        display_name="Altitude Sensor Disagreement (Airborne)",
        description="Simulated disagreement between independent altitude sources.",
        severity="HIGH",
        subsystem="ALTITUDE_SENSOR",
        safety_event_type="ALTITUDE_SENSOR_DISAGREEMENT_AIRBORNE",
        simulation_effects=[
            "Marks simulated altitude_sensor_status as DISAGREEMENT and altitude_reliable as False.",
            "Blocks altitude-dependent corrective maneuvers until validated/restored.",
        ],
        resolution_options=[
            CorrectiveActionType.RESTORE_SYSTEM,
            CorrectiveActionType.HOLD_TRAJECTORY,
        ],
    ),
    RecoverableFailureId.WEATHER_RADAR_FAILURE_AIRBORNE: RecoverableFailureEntry(
        failure_id=RecoverableFailureId.WEATHER_RADAR_FAILURE_AIRBORNE,
        display_name="Onboard Weather Radar Failure (Airborne)",
        description=(
            "Simulated onboard weather radar becomes unavailable. External AviationWeather.gov "
            "data remains separate and distinct."
        ),
        severity="LOW",
        subsystem="WEATHER_RADAR",
        safety_event_type="WEATHER_RADAR_FAILURE_AIRBORNE",
        simulation_effects=[
            "Marks simulated onboard_weather_radar_status as FAILED.",
            "Preserves external weather intelligence as a distinct non-onboard source.",
        ],
        resolution_options=[
            CorrectiveActionType.REASSESS_ROUTE,
            CorrectiveActionType.ADJUST_HEADING,
            CorrectiveActionType.RESTORE_SYSTEM,
        ],
    ),
}


def list_recoverable_catalog() -> list[RecoverableFailureEntry]:
    return list(RECOVERABLE_CATALOG.values())


def get_recoverable_entry(failure_id: RecoverableFailureId) -> RecoverableFailureEntry:
    return RECOVERABLE_CATALOG[failure_id]
