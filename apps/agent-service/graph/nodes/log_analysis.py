from langchain_mistralai import ChatMistralAI

from graph.state import AgentState

llm = ChatMistralAI(model="mistral-small-latest", temperature=0)

print("Using Mistral LLM for log analysis. If you want to switch back to Anthropic, change the .env and requirements.txt files and restart the service.",llm)

SYSTEM_PROMPT = """You are a log-analysis agent for a DevOps Copilot.
Given a CI/CD failure description, propose the most likely root cause in
2-3 sentences. Be specific and technical. If you're not confident, say so.
"""


def log_analysis_node(state: AgentState) -> AgentState:
    """Proposes a root cause for the failure.

    TODO: wire up Pinecone here — embed `raw_input`, query the
    `devops-copilot-incidents` index namespaced by project, and pass the
    top matches into the prompt as `similar_incidents` so the model grounds
    its answer in what actually happened before, not just this one log.
    """
    similar_incidents = state.get("similar_incidents", [])  # empty until Pinecone is wired

    response = llm.invoke([
        ("system", SYSTEM_PROMPT),
        ("human", state["raw_input"]),
    ])

    trace = state.get("trace", [])
    trace.append({
        "agent": "log_analysis",
        "tool_calls": ["pinecone.query (stubbed, returned 0 results)"],
        "output": response.content,
    })

    print("Log analysis node output:", response.content)
    return {
        **state,
        "root_cause": response.content,
        "similar_incidents": similar_incidents,
        "confidence": 0.5,  # placeholder until similarity scores feed into this
        "trace": trace,
    }