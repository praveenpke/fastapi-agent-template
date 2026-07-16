import { useEffect, useRef } from "react";
import type { ChatItem } from "../types";
import { ToolChip } from "./ToolChip";

interface Props {
  items: ChatItem[];
  busy: boolean;
}

export function ChatView({ items, busy }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [items]);

  return (
    <div className="chat-scroll">
      <div className="chat-inner">
        {items.length === 0 && (
          <div className="empty-state">
            <h2>LangGraph agent, ready.</h2>
            <p>
              Try <code>What is 12 * 34?</code> or <code>What time is it in Tokyo?</code> — tool
              calls show up inline, and every conversation is resumable from the sidebar.
            </p>
          </div>
        )}

        {items.map((item, i) => {
          switch (item.kind) {
            case "user":
              return (
                <div key={i} className="bubble-row user">
                  <div className="bubble user-bubble">{item.text}</div>
                </div>
              );
            case "assistant":
              return (
                <div key={i} className="bubble-row assistant">
                  <div className="avatar">◆</div>
                  <div className="bubble assistant-bubble">
                    {item.text}
                    {item.streaming && <span className="cursor" />}
                  </div>
                </div>
              );
            case "tool":
              return <ToolChip key={i} item={item} />;
            case "error":
              return (
                <div key={i} className="bubble-row assistant">
                  <div className="bubble error-bubble">⚠ {item.text}</div>
                </div>
              );
          }
        })}

        {busy && !items.some((i) => i.kind === "assistant" && i.streaming) && (
          <div className="bubble-row assistant">
            <div className="avatar">◆</div>
            <div className="bubble assistant-bubble thinking">thinking…</div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
