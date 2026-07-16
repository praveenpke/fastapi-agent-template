"""OpenTelemetry setup.

Tracing is a no-op unless OTEL_ENABLED=true. With OTEL_CONSOLE_EXPORT=true
spans print to stdout; for a real collector, set the standard OTLP env vars
(OTEL_EXPORTER_OTLP_ENDPOINT etc.) and install opentelemetry-exporter-otlp.

LangSmith needs no code: set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in
the environment and langchain/langgraph pick it up automatically.
"""

from __future__ import annotations

import logging

from opentelemetry import trace

logger = logging.getLogger(__name__)

_configured = False


def setup_tracing(app_name: str, enabled: bool, console_export: bool) -> None:
    """Install a real TracerProvider (idempotent). No-op when disabled."""
    global _configured
    if not enabled or _configured:
        return

    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider

    provider = TracerProvider(resource=Resource.create({"service.name": app_name}))

    if console_export:
        from opentelemetry.sdk.trace.export import (
            ConsoleSpanExporter,
            SimpleSpanProcessor,
        )

        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    try:
        # Optional dependency: pip install opentelemetry-exporter-otlp
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        logger.info("OTLP span exporter enabled")
    except ImportError:
        logger.debug("opentelemetry-exporter-otlp not installed; skipping OTLP export")

    trace.set_tracer_provider(provider)
    _configured = True
    logger.info("OpenTelemetry tracing enabled for %s", app_name)


def get_tracer(name: str) -> trace.Tracer:
    """Always safe to call; returns a no-op tracer unless setup_tracing ran."""
    return trace.get_tracer(name)
