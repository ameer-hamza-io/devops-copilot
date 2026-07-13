from typing import Literal, Optional, TypedDict


class TraceEvent(TypedDict):
    agent: str
    tool_calls: list[str]
    output: str


class AgentState(TypedDict, total=False):
    raw_input: str
    request_type: Literal["bug_report", "failed_build", "pr_review"]

    ci_logs: Optional[str]
    similar_incidents: list[dict]
    repo_context: Optional[dict]

    root_cause: Optional[str]
    confidence: float
    proposed_fix: Optional[str]

    # Every node appends one TraceEvent here. This list is what both the
    # dashboard's reasoning-trace view and the eval harness read from later.
    trace: list[TraceEvent]