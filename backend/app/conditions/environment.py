"""Environmental event catalogue & randomizer (Phase 10D).

Strictly distinguishes SIMULATED scenario events from REAL AviationWeather.gov
observations/advisories. Never fabricates live NOTAMs or airport closures.
"""

import random
import threading
import uuid
from datetime import datetime, timezone

from app.conditions.models import (
    EnvCategory,
    EnvironmentalCatalogEntry,
    EnvironmentalEvent,
    EnvSupportStatus,
    RandomizedConfig,
)
from app.simulation.failure_catalog import (
    FailureCatalogEntry,
    ImplementationStatus,
    list_failure_catalog,
)

ENVIRONMENT_CATALOG: dict[str, EnvironmentalCatalogEntry] = {
    "THUNDERSTORM_SIM": EnvironmentalCatalogEntry(
        condition_id="THUNDERSTORM_SIM",
        category=EnvCategory.WEATHER_DISRUPTION,
        display_name="Thunderstorm Exposure (Sim)",
        description="Simulated convective weather zone impacting route/airport.",
        severity="HIGH",
        support_status=EnvSupportStatus.SUPPORTED,
        scope_type="AIRPORT",
    ),
    "SEVERE_TURBULENCE_SIM": EnvironmentalCatalogEntry(
        condition_id="SEVERE_TURBULENCE_SIM",
        category=EnvCategory.WEATHER_DISRUPTION,
        display_name="Severe Turbulence (Sim)",
        description="Simulated turbulence advisory in region/corridor.",
        severity="HIGH",
        support_status=EnvSupportStatus.SUPPORTED,
        scope_type="REGION",
    ),
    "LOW_VISIBILITY_SIM": EnvironmentalCatalogEntry(
        condition_id="LOW_VISIBILITY_SIM",
        category=EnvCategory.WEATHER_DISRUPTION,
        display_name="Low Visibility (Sim)",
        description="Simulated low-visibility airport condition.",
        severity="MODERATE",
        support_status=EnvSupportStatus.SUPPORTED,
        scope_type="AIRPORT",
    ),
    "RUNWAY_CLOSURE_SIM": EnvironmentalCatalogEntry(
        condition_id="RUNWAY_CLOSURE_SIM",
        category=EnvCategory.AIRPORT_CONDITION,
        display_name="Runway Closure (Sim)",
        description="Simulated runway closure advisory (NOT a live NOTAM).",
        severity="HIGH",
        support_status=EnvSupportStatus.INFORMATIONAL,
        scope_type="AIRPORT",
    ),
    "RESTRICTED_AIRSPACE_SIM": EnvironmentalCatalogEntry(
        condition_id="RESTRICTED_AIRSPACE_SIM",
        category=EnvCategory.AIRSPACE_CONDITION,
        display_name="Restricted Airspace (Sim)",
        description="Simulated temporary airspace restriction.",
        severity="MODERATE",
        support_status=EnvSupportStatus.INFORMATIONAL,
        scope_type="AIRSPACE",
    ),
    "FUEL_SERVICE_OUTAGE_SIM": EnvironmentalCatalogEntry(
        condition_id="FUEL_SERVICE_OUTAGE_SIM",
        category=EnvCategory.AIRPORT_CONDITION,
        display_name="Fuel Service Outage (Sim)",
        description="Simulated airport fuel service unavailability.",
        severity="MODERATE",
        support_status=EnvSupportStatus.INFORMATIONAL,
        scope_type="AIRPORT",
    ),
    # --- Wildlife Hazards (Phase 10D.1 — strictly INFORMATIONAL, no fabricated damage) ---
    "BIRD_STRIKE_SIM": EnvironmentalCatalogEntry(
        condition_id="BIRD_STRIKE_SIM",
        category=EnvCategory.WILDLIFE_HAZARD,
        display_name="Bird Strike (Sim)",
        description="Simulated external wildlife/bird strike hazard. Does not simulate engine or structural damage.",
        severity="HIGH",
        support_status=EnvSupportStatus.INFORMATIONAL,
        scope_type="AIRPORT",
        note="SIMULATED wildlife hazard (INFORMATIONAL only). No automatic engine/structural damage or diversion.",
    ),
    "BIRD_ACTIVITY_AIRPORT_SIM": EnvironmentalCatalogEntry(
        condition_id="BIRD_ACTIVITY_AIRPORT_SIM",
        category=EnvCategory.WILDLIFE_HAZARD,
        display_name="Bird Activity Near Airport (Sim)",
        description="Simulated elevated bird activity advisory near airport vicinity.",
        severity="MODERATE",
        support_status=EnvSupportStatus.INFORMATIONAL,
        scope_type="AIRPORT",
        note="SIMULATED wildlife advisory (INFORMATIONAL only). Not a real airport wildlife report.",
    ),
    "WILDLIFE_ON_RUNWAY_SIM": EnvironmentalCatalogEntry(
        condition_id="WILDLIFE_ON_RUNWAY_SIM",
        category=EnvCategory.WILDLIFE_HAZARD,
        display_name="Wildlife on Runway (Sim)",
        description="Simulated wildlife presence reported on runway movement area.",
        severity="HIGH",
        support_status=EnvSupportStatus.INFORMATIONAL,
        scope_type="AIRPORT",
        note="SIMULATED wildlife hazard (INFORMATIONAL only). Not a live NOTAM.",
    ),
}


def list_env_catalog() -> list[EnvironmentalCatalogEntry]:
    return list(ENVIRONMENT_CATALOG.values())


def get_env_entry(condition_id: str) -> EnvironmentalCatalogEntry | None:
    return ENVIRONMENT_CATALOG.get(condition_id.strip().upper())


class ConditionsManager:
    """Thread-safe store for environmental events and disabled-by-default randomizers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.failure_random_config = RandomizedConfig(enabled=False)
        self.env_random_config = RandomizedConfig(enabled=False)
        self._env_events: list[EnvironmentalEvent] = []
        self._failure_events_generated = 0
        self._env_events_generated = 0
        self._last_failure_check: datetime | None = None
        self._last_failure_event: datetime | None = None
        self._last_env_check: datetime | None = None
        self._last_env_event: datetime | None = None

    def inject_env_event(
        self,
        condition_id: str,
        scope: str,
        *,
        simulation_id: str | None = None,
        simulation_run_id: str | None = None,
        description: str | None = None,
    ) -> EnvironmentalEvent:
        entry = get_env_entry(condition_id)
        if entry is None:
            raise ValueError(f"Unknown environmental condition_id '{condition_id}'.")
        ev = EnvironmentalEvent(
            event_id=f"env-{uuid.uuid4().hex[:8]}",
            condition_id=entry.condition_id,
            category=entry.category,
            severity=entry.severity,
            scope=scope.strip().upper(),
            description=description or entry.description,
            provenance="SIMULATED",
            active=True,
            simulation_id=simulation_id,
            simulation_run_id=simulation_run_id,
        )
        with self._lock:
            self._env_events.append(ev)
        return ev

    def resolve_env_event(self, event_id: str) -> EnvironmentalEvent | None:
        with self._lock:
            for ev in self._env_events:
                if ev.event_id == event_id:
                    ev.active = False
                    ev.end_time = datetime.now(tz=timezone.utc)
                    return ev
        return None

    def list_env_events(self, *, active_only: bool = False) -> list[EnvironmentalEvent]:
        with self._lock:
            items = list(self._env_events)
        if active_only:
            items = [e for e in items if e.active]
        items.sort(key=lambda e: e.start_time, reverse=True)
        return items

    def maybe_select_random_failure(
        self,
        *,
        flight_phase: str,
        active_failure_ids: set[str],
        seed: int | None = None,
        now: datetime | None = None,
    ) -> FailureCatalogEntry | None:
        """Stochastically pick a SUPPORTED eligible failure respecting config, cooldown & max."""
        cfg = self.failure_random_config
        if not cfg.enabled:
            return None
        ref = now or datetime.now(tz=timezone.utc)
        self._last_failure_check = ref

        if self._failure_events_generated >= cfg.max_events:
            return None
        if self._last_failure_event is not None:
            if (ref - self._last_failure_event).total_seconds() < cfg.cooldown_seconds:
                return None

        rng = random.Random(seed) if seed is not None else random.Random()
        if rng.random() >= cfg.probability_per_check:
            return None  # zero-event outcome is valid!

        phase = flight_phase.strip().upper()
        if cfg.eligible_phases and phase not in [p.upper() for p in cfg.eligible_phases]:
            return None

        candidates = [
            f
            for f in list_failure_catalog()
            if f.implementation_status == ImplementationStatus.SUPPORTED
            and phase in f.eligible_phases
            and f.failure_id not in active_failure_ids
            and (
                not cfg.eligible_categories
                or f.component in [c.upper() for c in cfg.eligible_categories]
            )
        ]
        if not candidates:
            return None
        chosen = rng.choice(candidates)
        self._failure_events_generated += 1
        self._last_failure_event = ref
        return chosen
