"""Deterministic local provider requiring zero external LLM availability."""

from app.agents.decision_support.models import DecisionContext, Recommendation
from app.agents.decision_support.providers.base import DecisionSupportProvider
from app.agents.decision_support.recommendation_engine import (
    generate_deterministic_recommendations,
)


class DeterministicLocalProvider(DecisionSupportProvider):
    """Rule-based advisory provider grounded strictly in validated inputs."""

    @property
    def name(self) -> str:
        return "deterministic_local"

    def generate(self, context: DecisionContext) -> list[Recommendation]:
        return generate_deterministic_recommendations(
            context, provider_used=self.name
        )
