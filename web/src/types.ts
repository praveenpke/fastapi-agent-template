// Transcript items rendered in the chat view.

export type ChatItem =
  | { kind: "user"; text: string }
  | { kind: "assistant"; text: string; streaming: boolean }
  | { kind: "tool"; name: string; input: unknown; output: string | null; running: boolean }
  | { kind: "error"; text: string };
