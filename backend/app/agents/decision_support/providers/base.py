"""Abstract AI provider interface for Phase 4 Decision Support."""

from abc import ABC, abstractmethod

from app.agents.decision_support.models import DecisionContext, Recommendation


class DecisionSupportProvider(ABC):
    """Provider contract allowing local deterministic or future LLM backends."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def generate(self, context: DecisionContext) -> list[Recommendation]: ...
