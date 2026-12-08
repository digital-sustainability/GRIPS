"""
Run context — manages per-run state (run_id, output directory) and the
root ``pipeline.run`` OTel span.

All step-level tracing is handled by ``@traced`` decorators on the pipeline
functions.  RunTracer only owns the root span and the run's file-system
artefact directory.

Usage:
    with RunTracer(prompt, parent_span=parent_span) as run_ctx:
        result = await run_pipeline_steps(run_ctx, ...)
        run_ctx.close(verified_count=4, total_pairs=6)
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from typing import Any

from opentelemetry import context as otel_context
from opentelemetry import trace
from openinference.semconv.trace import SpanAttributes

from shared.phoenix_setup import get_tracer
from shared.logging_config import get_logger

logger = get_logger("run-tracer")


class RunTracer:
    """
    Per-run state holder + root-span context manager.

    Keeps run_id, run_dir, and prompt for output file management.
    When used as a context manager, sets ``pipeline.run`` as the current
    OTel span so that all ``@traced`` functions called inside automatically
    nest under it.
    """

    def __init__(self, prompt: str, parent_span: trace.Span | None = None) -> None:
        from config import OUTPUT_PATH

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        short_id = uuid.uuid4().hex[:6]
        self.run_id = f"{ts}_{short_id}"
        self.prompt = prompt
        self.run_dir = OUTPUT_PATH / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self._run_start = time.perf_counter()
        self._otel_tracer = get_tracer("rag-pipeline")
        self._parent_span = parent_span
        self._root_span: trace.Span | None = None
        self._ctx_token: object | None = None
        self._closed = False

    # ── Context manager ────────────────────────────────────────────────────

    def __enter__(self) -> RunTracer:
        ctx = None
        if self._parent_span and self._parent_span.get_span_context().is_valid:
            ctx = trace.set_span_in_context(self._parent_span)

        self._root_span = self._otel_tracer.start_span("pipeline.run", context=ctx)
        self._root_span.set_attribute(SpanAttributes.OPENINFERENCE_SPAN_KIND, "CHAIN")
        self._root_span.set_attribute("run.id", self.run_id)
        self._root_span.set_attribute(
            SpanAttributes.INPUT_VALUE, _safe_json({"prompt": self.prompt[:400]})
        )

        # Attach root span to current context so @traced functions nest under it
        self._ctx_token = otel_context.attach(
            trace.set_span_in_context(self._root_span)
        )
        return self

    def __exit__(self, *exc) -> None:
        if self._ctx_token is not None:
            otel_context.detach(self._ctx_token)
            self._ctx_token = None
        # Safety net: end root span if close() was never called
        if not self._closed and self._root_span is not None:
            logger.warning("RunTracer.__exit__ without close() — ending root span")
            self._root_span.end()

    # ── Public API ─────────────────────────────────────────────────────────

    def close(
        self,
        verified_count: int,
        total_pairs: int,
        llm_calls: int = 0,
        token_usage: Any = None,
    ) -> None:
        """End the root span with summary attributes."""
        self._closed = True
        if self._root_span is None:
            return
        elapsed = time.perf_counter() - self._run_start

        self._root_span.set_attribute("run.duration_s", round(elapsed, 1))
        self._root_span.set_attribute("run.verified_count", verified_count)
        self._root_span.set_attribute("run.total_pairs", total_pairs)
        self._root_span.set_attribute("run.llm_calls", llm_calls)

        if token_usage is not None:
            self._root_span.set_attribute("run.tokens.input", token_usage.input_tokens)
            self._root_span.set_attribute("run.tokens.output", token_usage.output_tokens)
            self._root_span.set_attribute("run.tokens.total", token_usage.total)

        self._root_span.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            f"verified={verified_count}/{total_pairs} duration={elapsed:.1f}s",
        )
        self._root_span.end()

        logger.info(
            "Run complete — run_id=%s verified=%d/%d duration=%.1fs llm_calls=%d",
            self.run_id,
            verified_count,
            total_pairs,
            elapsed,
            llm_calls,
        )


def _safe_json(value: Any, max_chars: int = 200000) -> str:
    """Serialize value to JSON string, truncating if needed."""
    try:
        text = json.dumps(value, default=str, ensure_ascii=False)
    except Exception:
        text = str(value)
    if len(text) > max_chars:
        return text[:max_chars] + " ...[truncated]"
    return text
