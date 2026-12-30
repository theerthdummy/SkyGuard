"""LangGraph StateGraph topology builder for SkyGuard Phase 10G.2."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agentic.checkpointer import CheckpointerProvider, InMemoryCheckpointerProvider
from app.agentic.nodes import SupervisorNodes
from app.agentic.state import SupervisorState


def _route_after_triage(state: SupervisorState) -> list[str] | str:
    """Route nominal/stale events to END; qualifying events to parallel branches."""
    if state.get("triage_decision") == "INVESTIGATE":
        return ["weather_notam_agent", "alternate_planner_agent"]
    return END


def build_supervisor_graph(
    *,
    nodes: SupervisorNodes | None = None,
    checkpointer_provider: CheckpointerProvider | None = None,
) -> Any:
    """Compile the Phase 10H.2 SkyGuard LangGraph supervisor.

    Topology:
      START -> monitor_node -> triage_router
        |-- (nominal / non-qualifying / stale) -> END
        |-- (qualifying) -> [weather_notam_agent, alternate_planner_agent]
                               -> merge_investigation_results
                               -> human_approval_gate (native interrupt)
                               -> END (after future Phase 10H.3 resume)
    """
    n = nodes or SupervisorNodes()
    cp = checkpointer_provider or InMemoryCheckpointerProvider()

    builder = StateGraph(SupervisorState)
    builder.add_node("monitor_node", n.monitor_node)
    builder.add_node("triage_router", n.triage_router)
    builder.add_node("weather_notam_agent", n.weather_notam_agent)
    builder.add_node("alternate_planner_agent", n.alternate_planner_agent)
    builder.add_node("merge_investigation_results", n.merge_investigation_results)
    builder.add_node("human_approval_gate", n.human_approval_gate)

    builder.add_edge(START, "monitor_node")
    builder.add_edge("monitor_node", "triage_router")
    builder.add_conditional_edges(
        "triage_router",
        _route_after_triage,
        ["weather_notam_agent", "alternate_planner_agent", END],
    )
    # Fan-in: merge runs only after BOTH parallel investigation branches complete
    builder.add_edge(["weather_notam_agent", "alternate_planner_agent"], "merge_investigation_results")
    builder.add_edge("merge_investigation_results", "human_approval_gate")
    builder.add_edge("human_approval_gate", END)

    return builder.compile(checkpointer=cp.get_checkpointer())
