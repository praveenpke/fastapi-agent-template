# Production-Ready LangGraph + FastAPI Agent Backend Template

Reusable production harness for deploying reliable LangGraph agents at scale.

## Overview

A FastAPI backend template with async LangGraph execution, persistent checkpointers, tool registry, and secure API endpoints. Designed to accelerate production deployment of agentic systems with built-in observability, guardrails, and CI/CD support.

## Key Features

- **Async LangGraph execution** with persistent checkpointers and session management
- **Tool registry** for managing and sandboxing agent tools
- **Observability** via LangSmith + OpenTelemetry integration
- **Guardrails** with rate limiting and sandboxed tool execution
- **Docker + CI/CD** deployment architecture with error recovery
- **Secure API endpoints** with authentication and structured error handling

## Architecture

```
Client Request
    │
    ▼
FastAPI (async)
    │
    ├── Auth Middleware
    ├── Rate Limiter
    └── Agent Router
            │
            ▼
      LangGraph Agent
       ├── Checkpointer (persistent state)
       ├── Tool Registry
       └── Memory / Session Store
            │
            ▼
    LangSmith + OTel (observability)
```

## Tech Stack

- **Framework:** FastAPI, Uvicorn
- **Agent Runtime:** LangGraph, LangChain
- **Observability:** LangSmith, OpenTelemetry
- **Deployment:** Docker, GitHub Actions
- **Validation:** Pydantic v2

## Getting Started

```bash
git clone https://github.com/praveenpke/langgraph-fastapi-agent-template.git
cd langgraph-fastapi-agent-template
pip install -r requirements.txt
cp .env.example .env
docker compose up
```

## Usage

Use this template as a starting point for any LangGraph agent deployment. Powers the [Telegram Email Agent](https://github.com/praveenpke/telegram-email-agent-langgraph).

## Status

Work in progress — core template structure being implemented.
