"""Application factory: wires settings, persistence, agent graph, and routes."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app import __version__
from app.agent.graph import build_agent_graph
from app.agent.llm import get_chat_model
from app.agent.sessions import SessionStore
from app.api.errors import register_error_handlers
from app.api.routes import router
from app.config import Settings, get_settings
from app.middleware import (
    ApiKeyAuthMiddleware,
    RateLimitMiddleware,
    RequestLoggingMiddleware,
)
from app.observability.otel import setup_tracing
from app.tools import registry

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    setup_tracing(settings.app_name, settings.otel_enabled, settings.otel_console_export)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db_path = settings.checkpoint_db
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        conn = await aiosqlite.connect(db_path)
        try:
            checkpointer = AsyncSqliteSaver(conn)
            await checkpointer.setup()

            sessions = SessionStore(conn)
            await sessions.setup()

            model, provider = get_chat_model(settings)
            tools = registry.build_tools(
                allowlist=settings.allowed_tools,
                default_timeout=settings.tool_timeout_seconds,
            )
            logger.info("Agent tools: %s", sorted(t.name for t in tools))

            app.state.settings = settings
            app.state.llm_provider = provider
            app.state.tools = tools
            app.state.sessions = sessions
            app.state.graph = build_agent_graph(
                model, tools, checkpointer, system_prompt=settings.system_prompt
            )
            yield
        finally:
            await conn.close()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="Production-ready LangGraph + FastAPI agent backend template",
        lifespan=lifespan,
    )
    app.state.settings = settings

    # Middleware order (outermost first at request time): CORS -> logging ->
    # auth -> rate limit -> routes. add_middleware prepends, so add in reverse.
    app.add_middleware(RateLimitMiddleware, settings=settings)
    app.add_middleware(ApiKeyAuthMiddleware, settings=settings)
    app.add_middleware(RequestLoggingMiddleware)

    if settings.dev_mode:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
            allow_methods=["*"],
            allow_headers=["*"],
        )

    register_error_handlers(app)
    app.include_router(router)

    # Serve the built React app when present (single-container deployment).
    # Mounted last so API routes take precedence.
    static_dir = Path(settings.static_dir)
    if static_dir.is_dir():
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=static_dir, html=True), name="spa")
        logger.info("Serving frontend from %s", static_dir)

    return app


app = create_app()
