import { useCallback, useEffect, useRef, useState } from "react";
import { Sidebar } from "./components/Sidebar";
import { ChatView } from "./components/ChatView";
import { Composer } from "./components/Composer";
import {
  fetchHealth,
  fetchHistory,
  fetchSessions,
  streamChat,
  type HealthInfo,
  type HistoryMessage,
  type SessionInfo,
} from "./lib/api";
import type { ChatItem } from "./types";

/** Rebuild transcript items from persisted history (proves the checkpointer). */
function historyToItems(messages: HistoryMessage[]): ChatItem[] {
  const items: ChatItem[] = [];
  for (const m of messages) {
    if (m.role === "user") {
      items.push({ kind: "user", text: m.content });
    } else if (m.role === "assistant") {
      for (const tc of m.tool_calls) {
        items.push({ kind: "tool", name: tc.name, input: tc.args, output: null, running: false });
      }
      if (m.content) items.push({ kind: "assistant", text: m.content, streaming: false });
    } else if (m.role === "tool") {
      const pending = [...items]
        .reverse()
        .find((it) => it.kind === "tool" && it.name === m.name && it.output === null);
      if (pending && pending.kind === "tool") pending.output = m.content;
    }
  }
  return items;
}

export default function App() {
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [activeSession, setActiveSession] = useState<string | null>(null);
  const [items, setItems] = useState<ChatItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const activeRef = useRef<string | null>(null);
  activeRef.current = activeSession;

  const refreshSessions = useCallback(() => {
    fetchSessions().then(setSessions).catch(console.error);
  }, []);

  useEffect(() => {
    refreshSessions();
    fetchHealth().then(setHealth).catch(console.error);
  }, [refreshSessions]);

  const selectSession = useCallback(async (id: string | null) => {
    setActiveSession(id);
    if (id === null) {
      setItems([]);
      return;
    }
    try {
      const history = await fetchHistory(id);
      setItems(historyToItems(history.messages));
    } catch (err) {
      setItems([{ kind: "error", text: `Failed to load history: ${String(err)}` }]);
    }
  }, []);

  const send = useCallback(
    async (text: string) => {
      if (busy) return;
      setBusy(true);
      const startedIn = activeRef.current;
      setItems((prev) => [...prev, { kind: "user", text }]);

      await streamChat(text, startedIn, (event) => {
        // Ignore late events if the user switched sessions mid-stream.
        switch (event.type) {
          case "session":
            if (startedIn === null) {
              setActiveSession(event.sessionId);
              activeRef.current = event.sessionId;
            }
            break;
          case "token":
            setItems((prev) => {
              const next = [...prev];
              const last = next[next.length - 1];
              if (last?.kind === "assistant" && last.streaming) {
                next[next.length - 1] = { ...last, text: last.text + event.text };
              } else {
                next.push({ kind: "assistant", text: event.text, streaming: true });
              }
              return next;
            });
            break;
          case "tool_start":
            setItems((prev) => [
              ...prev,
              { kind: "tool", name: event.name, input: event.input, output: null, running: true },
            ]);
            break;
          case "tool_end":
            setItems((prev) => {
              const next = [...prev];
              for (let i = next.length - 1; i >= 0; i--) {
                const it = next[i];
                if (it.kind === "tool" && it.name === event.name && it.running) {
                  next[i] = { ...it, output: event.output, running: false };
                  break;
                }
              }
              return next;
            });
            break;
          case "done":
            setItems((prev) =>
              prev.map((it) => (it.kind === "assistant" ? { ...it, streaming: false } : it)),
            );
            break;
          case "error":
            setItems((prev) => [...prev, { kind: "error", text: event.message }]);
            break;
        }
      }).catch((err) => {
        setItems((prev) => [...prev, { kind: "error", text: String(err) }]);
      });

      setBusy(false);
      refreshSessions();
    },
    [busy, refreshSessions],
  );

  return (
    <div className="app">
      <Sidebar
        sessions={sessions}
        activeId={activeSession}
        onSelect={selectSession}
        onNewChat={() => selectSession(null)}
        health={health}
      />
      <main className="chat-pane">
        <header className="chat-header">
          <h1>{sessions.find((s) => s.id === activeSession)?.title ?? "New chat"}</h1>
          {health && (
            <span className={`provider-badge provider-${health.llm_provider}`}>
              {health.llm_provider === "anthropic" ? "Claude" : "offline fake model"}
            </span>
          )}
        </header>
        <ChatView items={items} busy={busy} />
        <Composer onSend={send} disabled={busy} />
      </main>
    </div>
  );
}
