"""Decision Support Service orchestrating provider execution and fallback."""

import logging
import threading

from app.agents.decision_support.models import (
    AircraftDecisionSummaryResponse,
    DecisionContext,
    Recommendation,
    RecommendationCategory,
    RecommendationSeverity,
    RecommendationStatus,
)
from app.agents.decision_support.providers.base import DecisionSupportProvider
from app.agents.decision_support.providers.local_provider import (
    DeterministicLocalProvider,
)

logger = logging.getLogger(__name__)

SEVERITY_RANK = {
    RecommendationSeverity.INFO: 0,
    RecommendationSeverity.LOW: 1,
    RecommendationSeverity.MODERATE: 2,
    RecommendationSeverity.HIGH: 3,
    RecommendationSeverity.CRITICAL: 4,
}


class DecisionSupportService:
    """Manages advisory recommendations with guaranteed deterministic fallback."""

    def __init__(self, primary_provider: DecisionSupportProvider | None = None) -> None:
        self._lock = threading.Lock()
        self._fallback = DeterministicLocalProvider()
        self._primary = primary_provider or self._fallback
        self._store: dict[str, Recommendation] = {}

    @property
    def provider_status(self) -> str:
        return f"{self._primary.name} (fallback: {self._fallback.name})"

    def assess(self, context: DecisionContext) -> list[Recommendation]:
        """Run primary provider and fall back deterministically on any error/invalid output."""
        recs: list[Recommendation]
        try:
            candidate = self._primary.generate(context)
            if not isinstance(candidate, list) or not all(
                isinstance(r, Recommendation) for r in candidate
            ):
                raise ValueError("Provider returned invalid recommendation schema.")
            recs = candidate
        except Exception as exc:
            logger.warning(
                "Primary decision-support provider '%s' failed (%s); using deterministic fallback.",
                self._primary.name,
                exc,
            )
            recs = self._fallback.generate(context)

        with self._lock:
            for r in recs:
                self._store[r.recommendation_id] = r
        return recs

    def list_recommendations(
        self,
        *,
        aircraft_id: str | None = None,
        simulation_id: str | None = None,
        severity: RecommendationSeverity | None = None,
        category: RecommendationCategory | None = None,
        status: RecommendationStatus | None = None,
    ) -> list[Recommendation]:
        with self._lock:
            items = list(self._store.values())
        if aircraft_id:
            items = [r for r in items if r.aircraft_id == aircraft_id]
        if simulation_id:
            items = [r for r in items if r.simulation_id == simulation_id]
        if severity:
            items = [r for r in items if r.severity == severity]
        if category:
            items = [r for r in items if r.category == category]
        if status:
            items = [r for r in items if r.status == status]
        items.sort(key=lambda r: r.created_at, reverse=True)
        return items

    def get_recommendation(self, recommendation_id: str) -> Recommendation | None:
        with self._lock:
            return self._store.get(recommendation_id)

    def update_status(
        self, recommendation_id: str, new_status: RecommendationStatus
    ) -> Recommendation | None:
        with self._lock:
            rec = self._store.get(recommendation_id)
            if rec is None:
                return None
            updated = rec.model_copy(update={"status": new_status})
            self._store[recommendation_id] = updated
            return updated

    def aircraft_summary(self, aircraft_id: str) -> AircraftDecisionSummaryResponse:
        items = self.list_recommendations(aircraft_id=aircraft_id)
        open_items = [r for r in items if r.status == RecommendationStatus.OPEN]
        highest = (
            max((r.severity for r in open_items), key=lambda s: SEVERITY_RANK[s])
            if open_items
            else None
        )
        return AircraftDecisionSummaryResponse(
            aircraft_id=aircraft_id,
            total_recommendations=len(items),
            open_count=len(open_items),
            highest_severity=highest,
            latest_recommendations=items[:10],
        )
