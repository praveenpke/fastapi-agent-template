import { useState } from "react";
import type { ChatItem } from "../types";

type ToolItem = Extract<ChatItem, { kind: "tool" }>;

export function ToolChip({ item }: { item: ToolItem }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="tool-row">
      <button
        className={`tool-chip ${item.running ? "running" : "finished"}`}
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        <span className="tool-icon">{item.running ? "⚙" : "✓"}</span>
        agent used tool <strong>{item.name}</strong>
        <span className="chevron">{open ? "▾" : "▸"}</span>
      </button>
      {open && (
        <div className="tool-details">
          <div className="tool-detail-block">
            <span className="tool-detail-label">input</span>
            <pre>{JSON.stringify(item.input, null, 2)}</pre>
          </div>
          <div className="tool-detail-block">
            <span className="tool-detail-label">output</span>
            <pre>{item.output ?? "…running"}</pre>
          </div>
        </div>
      )}
    </div>
  );
}
