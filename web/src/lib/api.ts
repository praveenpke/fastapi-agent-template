// Backend API client: sessions, history, and SSE chat streaming.

export interface SessionInfo {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ToolCallInfo {
  id: string;
  name: string;
  args: Record<string, unknown>;
}

export interface HistoryMessage {
  role: "user" | "assistant" | "tool" | "system";
  content: string;
  tool_calls: ToolCallInfo[];
  name: string | null;
}

export interface SessionHistory {
  session_id: string;
  title: string;
  messages: HistoryMessage[];
}

export interface HealthInfo {
  status: string;
  version: string;
  llm_provider: string;
  tools: string[];
}

export type StreamEvent =
  | { type: "session"; sessionId: string }
  | { type: "token"; text: string }
  | { type: "tool_start"; name: string; input: unknown }
  | { type: "tool_end"; name: string; output: string }
  | { type: "done" }
  | { type: "error"; message: string };

async function jsonOrThrow<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let message = `${resp.status} ${resp.statusText}`;
    try {
      const body = await resp.json();
      message = body?.error?.message ?? message;
    } catch {
      /* keep default message */
    }
    throw new Error(message);
  }
  return resp.json() as Promise<T>;
}

export const fetchHealth = () => fetch("/health").then((r) => jsonOrThrow<HealthInfo>(r));

export const fetchSessions = () =>
  fetch("/api/sessions").then((r) => jsonOrThrow<SessionInfo[]>(r));

export const fetchHistory = (sessionId: string) =>
  fetch(`/api/sessions/${encodeURIComponent(sessionId)}/history`).then((r) =>
    jsonOrThrow<SessionHistory>(r),
  );

/**
 * POST /api/chat and invoke `onEvent` for each SSE event as it arrives.
 */
export async function streamChat(
  message: string,
  sessionId: string | null,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const resp = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, session_id: sessionId ?? undefined }),
    signal,
  });
  if (!resp.ok || !resp.body) {
    let msg = `Request failed (${resp.status})`;
    try {
      const body = await resp.json();
      msg = body?.error?.message ?? msg;
    } catch {
      /* keep default message */
    }
    onEvent({ type: "error", message: msg });
    return;
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatch = (block: string) => {
    let event = "message";
    let data = "";
    for (const line of block.split("\n")) {
      if (line.startsWith("event: ")) event = line.slice(7).trim();
      else if (line.startsWith("data: ")) data += line.slice(6);
    }
    if (!data) return;
    let payload: Record<string, unknown>;
    try {
      payload = JSON.parse(data);
    } catch {
      return;
    }
    switch (event) {
      case "session":
        onEvent({ type: "session", sessionId: String(payload.session_id) });
        break;
      case "token":
        onEvent({ type: "token", text: String(payload.text ?? "") });
        break;
      case "tool_start":
        onEvent({ type: "tool_start", name: String(payload.name), input: payload.input });
        break;
      case "tool_end":
        onEvent({ type: "tool_end", name: String(payload.name), output: String(payload.output ?? "") });
        break;
      case "done":
        onEvent({ type: "done" });
        break;
      case "error":
        onEvent({ type: "error", message: String(payload.message ?? "Unknown error") });
        break;
    }
  };

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      dispatch(buffer.slice(0, idx));
      buffer = buffer.slice(idx + 2);
    }
  }
  if (buffer.trim()) dispatch(buffer);
}
