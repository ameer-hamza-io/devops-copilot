import json

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from graph.orchestrator import compiled_graph

app = FastAPI(title="DevOps Copilot Agent Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunRequest(BaseModel):
    raw_input: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/runs")
async def create_run(req: RunRequest):
    async def event_generator():
        initial_state = {"raw_input": req.raw_input, "trace": []}

        async for step in compiled_graph.astream(initial_state):
            for node_name, node_state in step.items():
                yield {
                    "event": "trace",
                    "data": json.dumps({
                        "node": node_name,
                        "trace": node_state.get("trace", [])[-1] if node_state.get("trace") else None,
                    }),
                }

        yield {"event": "done", "data": json.dumps({"status": "complete"})}

    return EventSourceResponse(event_generator())