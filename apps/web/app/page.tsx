"use client";

import { useState } from "react";
import { streamRun, TraceEvent } from "@/lib/api-client";

export default function Home() {
  const [input, setInput] = useState(
    "Build #482 failed on the test:integration step with a timeout connecting to postgres"
  );
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [running, setRunning] = useState(false);

  async function handleRun() {
    setEvents([]);
    setRunning(true);
    try {
      await streamRun(
        input,
        (event) => setEvents((prev) => [...prev, event]),
        () => setRunning(false)
      );
    } catch (err) {
      console.error(err);
      setRunning(false);
    }
  }

  return (
    <main style={{ maxWidth: 720, margin: "0 auto" }}>
      <h1>DevOps Copilot</h1>
      <p style={{ color: "#666" }}>
        Paste a failure description or CI log snippet and watch the agent trace.
      </p>

      <textarea
        value={input}
        onChange={(e) => setInput(e.target.value)}
        rows={4}
        style={{ width: "100%", padding: 8, fontFamily: "monospace" }}
      />

      <div style={{ marginTop: 12 }}>
        <button onClick={handleRun} disabled={running}>
          {running ? "Running..." : "Run"}
        </button>
      </div>

      <div style={{ marginTop: 24 }}>
        {events.map((e, i) => (
          <div
            key={i}
            style={{
              border: "1px solid #ddd",
              borderRadius: 8,
              padding: 12,
              marginBottom: 8,
            }}
          >
            <strong>{e.node}</strong>
            {e.trace && (
              <>
                <div style={{ fontSize: 12, color: "#888" }}>
                  tools: {e.trace.tool_calls.join(", ") || "none"}
                </div>
                <div style={{ marginTop: 4, whiteSpace: "pre-wrap" }}>{e.trace.output}</div>
              </>
            )}
          </div>
        ))}
      </div>
    </main>
  );
}