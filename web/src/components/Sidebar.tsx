import type { HealthInfo, SessionInfo } from "../lib/api";

interface Props {
  sessions: SessionInfo[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNewChat: () => void;
  health: HealthInfo | null;
}

function timeAgo(iso: string): string {
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}

export function Sidebar({ sessions, activeId, onSelect, onNewChat, health }: Props) {
  return (
    <aside className="sidebar">
      <div className="sidebar-top">
        <div className="logo">
          <span className="logo-mark">◆</span> Agent Chat
        </div>
        <button className="new-chat-btn" onClick={onNewChat}>
          + New chat
        </button>
      </div>

      <nav className="session-list">
        {sessions.length === 0 && <p className="session-empty">No sessions yet — say hi!</p>}
        {sessions.map((s) => (
          <button
            key={s.id}
            className={`session-item ${s.id === activeId ? "active" : ""}`}
            onClick={() => onSelect(s.id)}
            title={s.title}
          >
            <span className="session-title">{s.title}</span>
            <span className="session-time">{timeAgo(s.updated_at)}</span>
          </button>
        ))}
      </nav>

      <footer className="sidebar-footer">
        {health ? (
          <>
            <div className="health-row">
              <span className="dot dot-ok" /> backend v{health.version}
            </div>
            <div className="health-tools">tools: {health.tools.join(", ")}</div>
          </>
        ) : (
          <div className="health-row">
            <span className="dot dot-err" /> backend unreachable
          </div>
        )}
      </footer>
    </aside>
  );
}
