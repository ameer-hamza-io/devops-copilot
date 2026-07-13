from graph.state import AgentState


def router_node(state: AgentState) -> AgentState:
    """Classifies the incoming request.

    TODO: replace this rule-based stub with an LLM call once you add
    handling for bug_report / pr_review in addition to failed_build.
    """
    text = state["raw_input"].lower()

    if "pull request" in text or "pr #" in text:
        request_type = "pr_review"
    elif "build" in text or "ci" in text or "pipeline" in text:
        request_type = "failed_build"
    else:
        request_type = "bug_report"

    trace = state.get("trace", [])
    trace.append({
        "agent": "routerrrrrrrrrrrrrrrrrrrrrr",
        "tool_calls": [],
        "output": f"classified as {request_type}",
    })

    return {**state, "request_type": request_type, "trace": trace}