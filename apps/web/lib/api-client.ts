const AGENT_SERVICE_URL =
  process.env.NEXT_PUBLIC_AGENT_SERVICE_URL || "http://localhost:8000";

export type TraceEvent = {
  node: string;
  trace: { agent: string; tool_calls: string[]; output: string } | null;
};

/**
 * Kicks off a run and streams trace events as they arrive.
 * Uses fetch + ReadableStream instead of EventSource because EventSource
 * can't send a POST body (we need to send raw_input).
 */
export async function streamRun(
  rawInput: string,
  onEvent: (event: TraceEvent) => void,
  onDone: () => void
) {
  const res = await fetch(`${AGENT_SERVICE_URL}/api/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ raw_input: rawInput }),
  });

  console.log("Response status:", res.status);
  console.log("Response headers:", res);

  if (!res.body) throw new Error("No response body from agent service");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const chunks =buffer.split(/\r?\n\r?\n/)
    buffer = chunks.pop() || "";
    console.log('json buffer',JSON.stringify(buffer));


    for (const chunk of chunks) {
      const eventLine = chunk.split("\n").find((l) => l.startsWith("event:"));
      const dataLine = chunk.split("\n").find((l) => l.startsWith("data:"));
      console.log("EVENT LINE", eventLine);
      if (!dataLine) continue;
      console.log("no  DATA LINE", dataLine);
      const data = JSON.parse(dataLine.replace("data:", "").trim());
      const eventType = eventLine?.replace("event:", "").trim();

      if (eventType === "done") {
        onDone();
      } else {
        onEvent(data as TraceEvent);
      }
    }
  }
}