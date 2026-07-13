# DevOps Copilot — Architecture Decisions

Stack: **Next.js (frontend/dashboard)** + **Python/LangGraph (agent backend)** + **Pinecone (vector store)** + **Postgres (relational memory)** + **MCP (repo/tooling access)**

---

## 1. High-level system

```
┌─────────────────────┐        HTTPS/SSE        ┌──────────────────────────┐
│   Next.js Frontend   │◄────────────────────────►│   Python Agent Service    │
│  (dashboard, chat,   │   /api/chat, /api/trace   │  (FastAPI + LangGraph)   │
│   reasoning traces)  │                           └────────────┬─────────────┘
└─────────────────────┘                                         │
                                                                  │ tool calls
                          ┌───────────────────────────────────────┼───────────────────────┐
                          │                                       │                        │
                 ┌────────▼────────┐                   ┌──────────▼─────────┐   ┌──────────▼─────────┐
                 │  MCP Server(s)   │                   │      Pinecone       │   │      Postgres       │
                 │ GitHub/AzDO repo │                   │  (log embeddings,   │   │ (incidents, runs,   │
                 │ read, CI logs    │                   │   past failures)    │   │  eval results)      │
                 └──────────────────┘                   └─────────────────────┘   └─────────────────────┘
```

Two deployable services, one repo (monorepo). The frontend never talks to Pinecone/Postgres/MCP directly — everything goes through the agent service. This keeps your MCP credentials and API keys server-side only, and makes the frontend a pure consumer of a clean API.

---

## 2. Repo structure (monorepo)

```
devops-copilot/
├── apps/
│   ├── web/                     # Next.js app (dashboard + chat UI)
│   │   ├── app/
│   │   ├── components/
│   │   └── lib/api-client.ts    # typed client for the agent service
│   │
│   └── agent-service/           # Python FastAPI + LangGraph
│       ├── main.py              # FastAPI entrypoint, SSE streaming endpoint
│       ├── graph/
│       │   ├── orchestrator.py  # LangGraph StateGraph definition
│       │   ├── state.py         # shared State schema (TypedDict/Pydantic)
│       │   └── nodes/
│       │       ├── router.py
│       │       ├── log_analysis.py
│       │       ├── code_context.py
│       │       └── fix_drafting.py
│       ├── mcp/
│       │   └── client.py        # MCP client wrapper the agents call
│       ├── rag/
│       │   ├── pinecone_store.py
│       │   └── embed.py
│       ├── db/
│       │   ├── models.py        # SQLAlchemy models
│       │   └── session.py
│       └── evals/
│           └── run_eval.py
│
├── packages/
│   └── mcp-server/               # Your custom MCP server (Node or Python)
│       └── (exposes repo read, CI log fetch, PR create as MCP tools)
│
└── docker-compose.yml             # postgres + agent-service + web, local dev
```

**Why monorepo, two runtimes:** Next.js stays pure frontend (no Python interop pain), the agent service stays idiomatic LangGraph/Python. `docker-compose` ties them together for local dev; in prod they deploy separately (web → Vercel, agent-service → Railway/Fly.io/Render, since it needs long-running processes and SSE, which Vercel serverless handles poorly for this use case).

---

## 3. LangGraph orchestrator design

**State schema** (the object passed between every node):

```python
class AgentState(TypedDict):
    request_type: Literal["bug_report", "failed_build", "pr_review"]
    raw_input: str
    ci_logs: Optional[str]
    similar_incidents: list[dict]      # from Pinecone
    repo_context: Optional[dict]       # from MCP code-context agent
    root_cause: Optional[str]
    confidence: float
    proposed_fix: Optional[str]
    trace: list[dict]                  # every node appends {agent, tool_calls, output} here — this IS your observability data
```

**Graph shape:**

```
        ┌──────────┐
        │  router  │  ← classifies request_type, sets initial state
        └────┬─────┘
             │
      ┌──────┴───────┐
      ▼              ▼
┌───────────┐  ┌──────────────┐
│log_analysis│  │code_context  │  ← can run in parallel (LangGraph supports fan-out)
└─────┬──────┘  └──────┬───────┘
      └────────┬────────┘
               ▼
       ┌───────────────┐
       │ fix_drafting   │
       └───────┬────────┘
               ▼
             END
```

Use `StateGraph` with conditional edges from `router` (route to log_analysis only if `failed_build`, code_context always runs, etc.). Every node function should append to `state["trace"]` before returning — that's what feeds the dashboard's reasoning-trace view later, no separate logging system needed.

---

## 4. Sub-agent responsibilities

| Agent | Input | Tools it calls | Output |
|---|---|---|---|
| **router** | raw user request | none (pure classification LLM call) | `request_type` |
| **log_analysis** | CI/CD logs | Pinecone similarity search over past failure embeddings | `similar_incidents`, draft `root_cause` |
| **code_context** | repo path/PR ref | MCP tools: `read_file`, `search_repo`, `get_pr_diff` | `repo_context` (real code, not guessed) |
| **fix_drafting** | `root_cause` + `repo_context` | Claude API (tool use for structured patch output) | `proposed_fix` |

Keep each node as a **thin function**: fetch context → one LLM call with that context → structured output (use Pydantic + `with_structured_output` so `root_cause`/`confidence`/`proposed_fix` come back typed, not regex-parsed from prose).

---

## 5. MCP server design

Build one custom MCP server exposing 3–4 tools — don't try to wrap the entire GitHub/Azure DevOps API:

- `search_repo(query, repo)` → grep-like search across a checked-out or API-fetched repo
- `read_file(path, repo, ref)` → file contents at a given ref
- `get_ci_logs(build_id)` → raw CI log text
- `create_pr_comment(repo, pr_id, body)` → the only *write* tool; gate this behind an explicit human-approval step in the dashboard, don't let the agent auto-post

Since your agent runtime is Python, write the MCP server in Python too (`mcp` SDK) — one less context switch, and LangGraph has first-class MCP client support via `langchain-mcp-adapters`.

---

## 6. Pinecone schema

One index, namespaced per project (so `ClipFlow`, `client-projects`, etc. don't bleed into each other's RAG results):

```
index: devops-copilot-incidents
namespace: {project_slug}
vector metadata:
  - incident_id
  - error_signature (short string, also embedded)
  - root_cause (text)
  - resolution (text)
  - timestamp
  - resolved_by ("agent" | "human")
```

Embed the **error signature + stack trace**, not the full raw log (too noisy, hurts retrieval quality). Store the full log in Postgres and just link `incident_id`.

---

## 7. Postgres schema (relational memory + evals)

```sql
incidents(id, project_id, error_signature, full_log, root_cause, resolution, resolved_by, created_at)
agent_runs(id, incident_id, trace_json, confidence, duration_ms, created_at)
eval_cases(id, project_id, input_log, expected_root_cause)
eval_results(id, eval_case_id, agent_run_id, correct boolean, created_at)
```

`agent_runs.trace_json` stores the exact `state["trace"]` list from LangGraph — this is what both the dashboard and the eval harness read from. One source of truth for "what did the agent actually do."

---

## 8. API contract (Next.js ↔ agent service)

```
POST /api/runs                 → kick off a new agent run, returns run_id
GET  /api/runs/{id}/stream     → SSE stream of trace events as the graph executes
GET  /api/runs/{id}            → final state (root_cause, proposed_fix, confidence)
GET  /api/runs?project=x       → run history for dashboard list view
POST /api/eval/run             → trigger eval harness, returns pass/fail per case
```

Stream via SSE (not WebSockets) — LangGraph's `.astream()` yields state updates naturally as an async generator, which maps directly onto SSE with minimal glue code.

---

## 9. Observability (your "differentiator" from the doc)

You get this almost for free if you follow §3–§7: `trace` in state → `trace_json` in Postgres → rendered as a timeline in the Next.js dashboard (agent name, tool called, latency, output snippet, confidence). No separate logging framework needed for the MVP — Postgres + the trace column is enough. Add LangSmith later only if you want deeper LangGraph-native tracing during development.

---

## 10. Suggested build order (maps to your Week 1–6 plan)

1. `agent-service` skeleton: FastAPI + single LangGraph node (log_analysis only) + Pinecone, no MCP yet. Seed Pinecone with ClipFlow's real error logs.
2. Add MCP server + `code_context` node + router with conditional routing.
3. Wire `apps/web` to `/api/runs` + SSE stream, basic chat-style UI.
4. Build the reasoning-trace dashboard view off `trace_json`.
5. Add `eval_cases`/`eval_results` + a script that runs all eval cases against the current graph and reports accuracy.
6. README with the architecture diagram from §1 and your eval numbers — this is your hiring-signal artifact as much as the code.

---

**Key libraries:** `langgraph`, `langchain-mcp-adapters`, `langchain-pinecone`, `fastapi`, `sqlalchemy` + `psycopg`, `pydantic`. Frontend: `ai` SDK (Vercel) works well for consuming SSE streams from a custom backend if you don't want to hand-roll the EventSource client.
