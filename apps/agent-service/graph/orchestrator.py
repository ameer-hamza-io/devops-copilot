from langgraph.graph import END, StateGraph

from graph.nodes.log_analysis import log_analysis_node
from graph.nodes.router import router_node
from graph.state import AgentState


def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("router", router_node)
    graph.add_node("log_analysis", log_analysis_node)

    graph.set_entry_point("router")
    graph.add_edge("router", "log_analysis")
    # TODO: once code_context + fix_drafting exist, replace the line above
    # with conditional edges off `request_type`, e.g. failed_build ->
    # log_analysis, pr_review -> code_context, then both -> fix_drafting.
    graph.add_edge("log_analysis", END)

    return graph.compile()


compiled_graph = build_graph()