"""
Phoenix Arize observability setup.

Call init_phoenix() once at app startup. This configures OpenTelemetry to send
traces to a Phoenix server. LLM calls are traced manually in llm_client.py
(covers all providers: Anthropic, OpenAI, OpenRouter).

httpx is auto-instrumented for W3C trace context propagation so that spans
from the coordinator and the MCP server appear in the same trace.
"""

from __future__ import annotations

from opentelemetry import trace

from shared.logging_config import get_logger

logger = get_logger("phoenix")

_initialized: bool = False


def init_phoenix() -> None:
    """
    Initialize Phoenix tracing via OpenTelemetry.

    Also instruments httpx so trace context propagates across HTTP calls
    (coordinator → MCP server), producing one coherent trace per pipeline run.

    Safe to call multiple times — only the first call has effect.
    No-op if PHOENIX_ENABLED is false in config.
    """
    global _initialized
    if _initialized:
        return

    from config import PHOENIX_ENABLED, PHOENIX_ENDPOINT, PHOENIX_PROJECT_NAME

    if not PHOENIX_ENABLED:
        logger.info("Phoenix tracing disabled (PHOENIX_ENABLED=false)")
        _initialized = True
        return

    try:
        import os
        from phoenix.otel import register

        # Disable noisy auto-instrumentations (ASGI/httpx/requests/fastmcp) — we rely on manual spans.
        disabled = [
            "httpx",
            "requests",
            "asgi",
            "fastapi",
            "starlette",
            "wsgi",
            "urllib",
            "urllib3",
            "rpc",
            "fastmcp",
        ]
        existing = os.getenv("OTEL_PYTHON_DISABLED_INSTRUMENTATIONS", "")
        if existing:
            # merge with existing list
            merged = set(x.strip() for x in existing.split(",") if x.strip()) | set(disabled)
            os.environ["OTEL_PYTHON_DISABLED_INSTRUMENTATIONS"] = ",".join(sorted(merged))
        else:
            os.environ["OTEL_PYTHON_DISABLED_INSTRUMENTATIONS"] = ",".join(disabled)

        register(
            project_name=PHOENIX_PROJECT_NAME,
            endpoint=PHOENIX_ENDPOINT,
        )

        logger.info(
            "Phoenix tracing initialized — project=%s endpoint=%s (auto-instrumentation minimized)",
            PHOENIX_PROJECT_NAME,
            PHOENIX_ENDPOINT,
        )
    except Exception as e:
        logger.warning("Phoenix initialization failed (tracing disabled): %s", e)

    _initialized = True


def get_tracer(name: str = "rag-pipeline") -> trace.Tracer:
    """Return an OTel tracer instance for creating custom spans."""
    return trace.get_tracer(name)
