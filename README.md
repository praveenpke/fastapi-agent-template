# Production-Ready LangGraph + FastAPI Agent Backend Template

[![CI](https://github.com/praveenpke/fastapi-agent-template/actions/workflows/ci.yml/badge.svg)](https://github.com/praveenpke/fastapi-agent-template/actions/workflows/ci.yml)

A reusable production harness for deploying LangGraph agents: an async FastAPI
backend with persistent checkpointing, a decorator-based tool registry,
SSE streaming, auth, rate limiting, and observability — plus a React chat
frontend so the whole thing is usable end to end out of the box.

**Runs with zero configuration.** Without an `ANTHROPIC_API_KEY` the backend
falls back to a deterministic offline fake model that still exercises the full
agent loop (LLM → tool call → tool result → LLM), so you can develop, demo,
and run the entire test suite with no API key and no network.

## Key Features

- **Async LangGraph agent** — ReAct-style graph (`agent ⇄ tools`) built as an
  explicit `StateGraph`, with a **persistent SQLite checkpointer**
  (`langgraph-checkpoint-sqlite`) keyed by session/thread id. Conversations
  survive restarts and are resumable from the UI.
- **Tool registry** — register tools with a decorator; per-tool **timeouts**
  and an env-driven **allowlist**. Ships with 4 dependency-free example tools:
  `calculator`, `current_time`, `text_stats`, `unit_convert`.
- **LLM provider layer** — Anthropic Claude (`langchain-anthropic`, default
  model `claude-opus-4-8`) when a key is present; deterministic fake
  tool-calling model otherwise.
- **SSE streaming API** — `POST /api/chat` streams `token`, `tool_start`,
  `tool_end`, `session`, `done`, and `error` events.
- **Guardrails** — `X-API-Key` auth (constant-time compare, disabled in dev
  mode), in-memory sliding-window rate limiter, structured JSON errors, safe
  AST-based calculator (no `eval`).
- **Observability** — OpenTelemetry spans around graph nodes and tool calls,
  request logging, optional LangSmith tracing via env vars.
- **React chat frontend** — dark-themed UI with streaming responses,
  collapsible tool-call chips, and a session sidebar that proves the
  checkpointer works.
- **Docker + CI** — multi-stage image (frontend build → single Python
  container serving API + UI), docker-compose, GitHub Actions (lint, tests,
  frontend build, docker build).

## Architecture

```
Browser (React + Vite, SSE client)
    │  /api/* (dev: Vite proxy → :8000; prod: same container)
    ▼
FastAPI (async)
    ├── Request logging ──► structured logs
    ├── API-key auth (X-API-Key, skipped in dev mode)
    ├── Rate limiter (sliding window, per key/IP)
    └── /api/chat ──► LangGraph StateGraph
                        ├── agent node ──► Claude / fake model (streamed)
                        ├── tools node ──► Tool Registry (timeouts, allowlist)
                        └── AsyncSqliteSaver checkpointer ─┐
                                                           ▼
    /api/sessions, /api/sessions/{id}/history ◄── SQLite (checkpoints + session index)

    OpenTelemetry spans (agent.chat / agent.llm / agent.tool) + LangSmith (env)
```

## Tech Stack

| Layer | Tech |
| --- | --- |
| API | FastAPI, Uvicorn, Pydantic v2 |
| Agent runtime | LangGraph 1.x, LangChain Core, langgraph-checkpoint-sqlite |
| LLM | Anthropic Claude (`langchain-anthropic`) or offline fake model |
| Frontend | React 19, Vite 6, TypeScript (no CSS framework) |
| Observability | OpenTelemetry, LangSmith (optional) |
| Tooling | uv, ruff, pytest, GitHub Actions, Docker |

## Getting Started

### Backend

Requires Python 3.11+. With [uv](https://docs.astral.sh/uv/) (recommended):

```bash
git clone https://github.com/praveenpke/fastapi-agent-template.git
cd fastapi-agent-template
uv sync
cp .env.example .env          # optional — everything runs with defaults
uv run uvicorn app.main:app --reload --port 8000
```

Or with plain pip:

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Smoke-test it:

```bash
curl http://127.0.0.1:8000/health
curl -N -X POST http://127.0.0.1:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What is 12 * 34?"}'
```

You'll see the SSE stream: a `session` event, `tool_start`/`tool_end` for the
calculator, streamed `token` events, then `done`.

### Frontend

```bash
cd web
npm install
npm run dev        # http://localhost:5173 (proxies /api and /health to :8000)
```

### Docker (API + UI in one container)

```bash
docker compose up --build
# open http://localhost:8000
```

The image builds the React app, serves it from FastAPI, runs with
`DEV_MODE=false`, and persists SQLite state in the `agent-data` volume. Put
`ANTHROPIC_API_KEY` / `API_KEY` in a local `.env` (compose picks it up).

## Configuration

All settings come from env vars / `.env` (see [.env.example](.env.example)):

| Variable | Default | Description |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | — | Enables real Claude; unset = offline fake model |
| `ANTHROPIC_MODEL` | `claude-opus-4-8` | Claude model id |
| `DEV_MODE` | `true` | Disables auth, enables CORS for the Vite dev server |
| `API_KEY` | — | Required `X-API-Key` value (enforced when `DEV_MODE=false`) |
| `RATE_LIMIT_ENABLED` | `true` | Toggle the in-memory rate limiter |
| `RATE_LIMIT_PER_MINUTE` | `60` | Sliding-window limit per API key / client IP |
| `CHECKPOINT_DB` | `data/agent.sqlite` | SQLite file for checkpoints + sessions |
| `TOOL_ALLOWLIST` | *(all)* | Comma-separated tool names exposed to the agent |
| `TOOL_TIMEOUT_SECONDS` | `10` | Default per-tool timeout |
| `SYSTEM_PROMPT` | built-in | Agent system prompt |
| `OTEL_ENABLED` | `false` | Turn on OpenTelemetry tracing |
| `OTEL_CONSOLE_EXPORT` | `false` | Print spans to stdout |
| `LANGSMITH_TRACING` / `LANGSMITH_API_KEY` | — | LangSmith tracing (auto-wired) |

## API

| Endpoint | Description |
| --- | --- |
| `GET /health` | Status, version, LLM provider, registered tools (always public) |
| `POST /api/chat` | `{"message": "...", "session_id": "optional"}` → SSE stream |
| `GET /api/sessions` | List sessions (id, title, timestamps) |
| `GET /api/sessions/{id}/history` | Full transcript incl. tool calls/results |

SSE events from `/api/chat`:

| Event | Payload |
| --- | --- |
| `session` | `{session_id}` — echo/newly created thread id |
| `token` | `{text}` — streamed assistant text delta |
| `tool_start` | `{name, input}` |
| `tool_end` | `{name, output}` |
| `done` | `{session_id}` |
| `error` | `{code, message}` |

All non-2xx responses use a structured body:
`{"error": {"code": "rate_limited", "message": "..."}}`.

## Adding a Tool

```python
# app/tools/builtin.py (or your own module imported in app/tools/__init__.py)
from app.tools.registry import registry

@registry.register(timeout=5.0)
def word_reverse(text: str) -> str:
    """Reverse the words in a sentence."""   # the model reads this docstring
    return " ".join(reversed(text.split()))
```

That's it — restart and the tool shows up in `/health`, the agent can call it,
and the UI renders its calls as chips. Sync tools run in a worker thread; async
tools are awaited; both are cut off at their timeout with a structured error
message returned to the model.

## Testing

```bash
uv run pytest        # 31 tests, no API key or network needed
uv run ruff check .
cd web && npm run build   # TypeScript strict + Vite build
```

Coverage includes: chat round-trip with the fake model (tokens + tool events),
checkpointer persistence across requests, session isolation, history endpoint,
auth on/off/dev-mode, rate-limit window math and 429 behavior, tool registry
registration/allowlist/timeouts, and the built-in tools.

## Screenshots

Dark-themed chat UI with streaming responses, collapsible tool-call chips, and
a resumable session sidebar:

![Chat UI — streaming answers, calculator tool chips, resumable sessions](docs/screenshot-chat.png)

*(Captured against the offline fake model — no API key needed to reproduce.)*

## Project Structure

```
app/
  main.py               # app factory, lifespan (DB, graph), middleware wiring
  config.py             # pydantic-settings (env / .env)
  agent/
    graph.py            # StateGraph: agent node ⇄ tools node + checkpointer
    llm.py              # provider layer (Claude or fake)
    fake_llm.py         # deterministic offline tool-calling model
    sessions.py         # session index table (list/resume threads)
  tools/
    registry.py         # decorator registry, timeouts, allowlist
    builtin.py          # calculator, current_time, text_stats, unit_convert
  api/
    routes.py           # /api/chat (SSE), /api/sessions, /health
    schemas.py          # Pydantic v2 models
    errors.py           # structured error handlers
  middleware/           # auth, rate limit, request logging (pure ASGI)
  observability/otel.py # OpenTelemetry setup + tracer helper
tests/                  # pytest + httpx (ASGI transport, lifespan-managed)
web/                    # React + Vite + TS chat frontend
Dockerfile              # multi-stage: node build → python runtime
docker-compose.yml
.github/workflows/ci.yml
```

## Design Decisions

- **Fake model as a first-class provider** — the agent loop, streaming, and
  persistence are all testable in CI without secrets; the UI badge makes it
  obvious which provider is live.
- **Manual `StateGraph` instead of a prebuilt agent** — keeps the tool node
  under our control for registry timeouts, OTel spans, and structured error
  ToolMessages.
- **Pure-ASGI middleware** (not `BaseHTTPMiddleware`) so SSE responses stream
  through unbuffered.
- **Single SQLite file** for checkpoints and the session index, shared through
  one serialized `aiosqlite` connection — no lock contention, trivial backups.
  Swap for Postgres (`langgraph-checkpoint-postgres`) when scaling out.
- **In-memory rate limiter** — right-sized for a single process; the class is
  isolated so a Redis-backed implementation is a drop-in replacement.

## Status

Functional end to end: agent loop, persistence, streaming UI, auth,
rate limiting, Docker, CI. Powers experiments like a Telegram email agent.
