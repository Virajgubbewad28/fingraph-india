from langgraph.graph import StateGraph, END
from core.graph.state import ResearchState
from core.graph.nodes import (
    data_collection_node,
    bull_analyst_node,
    bear_forensic_node,
    arbiter_synthesizer_node,
    deterministic_audit_node,
)


def route_after_audit(state: ResearchState) -> str:
    """Conditional edge: loops back to Arbiter if audit fails (max 1 retry to save API quota)."""
    if state.get("audit_passed", False):
        return END
    if state.get("revision_count", 0) >= 2:
        return END
    return "arbiter_synthesizer"


def build_research_graph():
    """Compiles the cyclic LangGraph multi-agent state machine."""
    workflow = StateGraph(ResearchState)

    workflow.add_node("data_collector", data_collection_node)
    workflow.add_node("bull_analyst", bull_analyst_node)
    workflow.add_node("bear_forensic", bear_forensic_node)
    workflow.add_node("arbiter_synthesizer", arbiter_synthesizer_node)
    workflow.add_node("audit_gate", deterministic_audit_node)

    # Sequential execution to respect free-tier RPM rate limits
    workflow.set_entry_point("data_collector")
    workflow.add_edge("data_collector", "bull_analyst")
    workflow.add_edge("bull_analyst", "bear_forensic")
    workflow.add_edge("bear_forensic", "arbiter_synthesizer")
    workflow.add_edge("arbiter_synthesizer", "audit_gate")

    workflow.add_conditional_edges(
        "audit_gate",
        route_after_audit,
        {
            "arbiter_synthesizer": "arbiter_synthesizer",
            END: END,
        },
    )

    return workflow.compile()
