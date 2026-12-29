"""LangGraph state machine connecting Calling, Detail (RAG), and Decision agents."""

from functools import partial
from langgraph.graph import END, StateGraph

from app.agents.calling import calling_node
from app.agents.decision import decision_node
from app.agents.detail import detail_node
from app.llm import configure_langsmith
from app.state import AgentState


def _route_after_calling(state: AgentState) -> str:
    step = state.get("next_step", "end")
    if step in ("detail", "decision"):
        return step
    return END


def _route_after_detail(state: AgentState) -> str:
    if state.get("next_step") == "decision":
        return "decision"
    return END


def build_graph(timeout_override: float | None = None):
    """Compile the shared-state LangGraph workflow."""
    graph = StateGraph(AgentState)
    graph.add_node("calling", calling_node)
    graph.add_node("detail", partial(detail_node, timeout_override=timeout_override))
    graph.add_node("decision", decision_node)

    graph.set_entry_point("calling")
    graph.add_conditional_edges(
        "calling",
        _route_after_calling,
        {"detail": "detail", "decision": "decision", END: END},
    )
    graph.add_conditional_edges(
        "detail",
        _route_after_detail,
        {"decision": "decision", END: END},
    )
    graph.add_edge("decision", END)
    return graph.compile()


def run_turn(
    state: AgentState,
    user_input: str,
    timeout_override: float | None = None,
) -> AgentState:
    """Execute one conversational turn through the compiled LangGraph graph."""
    configure_langsmith()
    app = build_graph(timeout_override=timeout_override)
    next_state: AgentState = {
        **state,
        "user_input": user_input,
        "tentative_asked": state.get("decision_action") == "tentative_ask_slot",
        "decision_action": None,
        "extracted": None,
        "rag_answer": None,
        "needs_human": False,
        "human_reason": "",
        "bot_reply": "",
    }
    return app.invoke(next_state)
