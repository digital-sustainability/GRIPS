"""
Tracing decorator for OpenTelemetry / Phoenix Arize.

Replaces per-function span boilerplate with a single @traced(...) decorator.
Handles context propagation, sync/async, span attributes, and error recording.

Usage:
    from shared.tracing import traced, set_retrieval_documents

    @traced("websearch.raw_search", kind="RETRIEVER", tracer="websearch",
            input="query", arg_attrs={"tavily.max_results": "max_results"})
    async def search(query, max_results=50, *, __span__=None):
        # __span__ is the active OTel span — use for imperative attributes
        __span__.set_attribute("tavily.result_count", len(results))
        set_retrieval_documents(__span__, results, ...)
        return WebSearchRawResponse(...)
"""

from __future__ import annotations

import functools
import inspect
from typing import Any, Callable

from opentelemetry import trace
from openinference.semconv.trace import SpanAttributes

from shared.phoenix_setup import get_tracer
from config import SPAN_INPUT_MAX_CHARS


def traced(
    span_name: str | Callable[..., str],
    *,
    kind: str,
    tracer: str = "rag-pipeline",
    input: str | Callable[..., str] | None = None,
    output: Callable[..., str] | None = None,
    attrs: dict[str, Any] | None = None,
    arg_attrs: dict[str, str] | None = None,
) -> Callable:
    """
    Decorator that wraps a function in an OTel span with OpenInference attributes.

    Args:
        span_name:  Static string or callable(bound_args) -> str for dynamic names.
        kind:       OpenInference span kind: TOOL, RETRIEVER, CHAIN, LLM, EMBEDDING.
        tracer:     Tracer name passed to get_tracer().
        input:      Parameter name (str) or callable(bound_args) -> str for INPUT_VALUE.
        output:     Callable(return_value) -> str for OUTPUT_VALUE. If None, not set
                    automatically (use __span__ for complex cases).
        attrs:      Static attributes set on span creation.
        arg_attrs:  Maps span attribute names to function parameter names,
                    e.g. {"tavily.max_results": "max_results"}.

    If the decorated function declares a ``__span__`` parameter, the active
    OTel span is injected so the function can set attributes imperatively.
    """

    def decorator(fn: Callable) -> Callable:
        sig = inspect.signature(fn)
        wants_span = "__span__" in sig.parameters
        is_async = inspect.iscoroutinefunction(fn)
        otel_tracer = get_tracer(tracer)

        def _resolve_ctx(bound_args: dict) -> trace.Context | None:
            """Build parent context: explicit parent_span param > current span."""
            ps = bound_args.get("parent_span")
            if ps is not None and hasattr(ps, "get_span_context"):
                sc = ps.get_span_context()
                if sc and sc.is_valid:
                    return trace.set_span_in_context(ps)
            current = trace.get_current_span()
            if current and current.get_span_context().is_valid:
                return trace.set_span_in_context(current)
            return None

        def _resolve_name(bound_args: dict) -> str:
            if callable(span_name):
                return span_name(bound_args)
            return span_name

        def _set_input_attrs(span: trace.Span, bound_args: dict) -> None:
            span.set_attribute(SpanAttributes.OPENINFERENCE_SPAN_KIND, kind)
            if attrs:
                for k, v in attrs.items():
                    span.set_attribute(k, v)
            if arg_attrs:
                for attr_name, param_name in arg_attrs.items():
                    if param_name in bound_args:
                        span.set_attribute(attr_name, bound_args[param_name])
            if input is not None:
                if isinstance(input, str):
                    val = bound_args.get(input, "")
                    span.set_attribute(SpanAttributes.INPUT_VALUE, str(val)[:SPAN_INPUT_MAX_CHARS])
                elif callable(input):
                    span.set_attribute(SpanAttributes.INPUT_VALUE, input(bound_args))

        def _set_output_attrs(span: trace.Span, result: Any) -> None:
            if output is not None:
                try:
                    span.set_attribute(SpanAttributes.OUTPUT_VALUE, output(result))
                except Exception:
                    pass

        if is_async:

            @functools.wraps(fn)
            async def wrapper(*args, **kwargs):
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                ba = dict(bound.arguments)
                ctx = _resolve_ctx(ba)
                name = _resolve_name(ba)

                with otel_tracer.start_as_current_span(name, context=ctx) as span:
                    _set_input_attrs(span, ba)
                    if wants_span:
                        ba["__span__"] = span
                        # Rebuild call args from bound arguments
                        bound.arguments.update(ba)
                        result = await fn(*bound.args, **bound.kwargs)
                    else:
                        result = await fn(*args, **kwargs)
                    _set_output_attrs(span, result)
                    return result

        else:

            @functools.wraps(fn)
            def wrapper(*args, **kwargs):
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                ba = dict(bound.arguments)
                ctx = _resolve_ctx(ba)
                name = _resolve_name(ba)

                with otel_tracer.start_as_current_span(name, context=ctx) as span:
                    _set_input_attrs(span, ba)
                    if wants_span:
                        ba["__span__"] = span
                        bound.arguments.update(ba)
                        result = fn(*bound.args, **bound.kwargs)
                    else:
                        result = fn(*args, **kwargs)
                    _set_output_attrs(span, result)
                    return result

        return wrapper

    return decorator


def set_retrieval_documents(
    span: trace.Span,
    documents: list,
    *,
    content_fn: Callable,
    score_fn: Callable | None = None,
    id_fn: Callable | None = None,
    max_docs: int = 20,
    max_content: int = 500,
) -> None:
    """
    Set retrieval.documents.{i}.document.* attributes on a span.

    Encapsulates the per-document attribute loop used across retrievers.
    """
    span.set_attribute("retrieval.document_count", len(documents))
    for i, doc in enumerate(documents[:max_docs]):
        prefix = f"retrieval.documents.{i}.document"
        span.set_attribute(f"{prefix}.content", str(content_fn(doc))[:max_content])
        if score_fn is not None:
            span.set_attribute(f"{prefix}.score", score_fn(doc))
        if id_fn is not None:
            span.set_attribute(f"{prefix}.id", str(id_fn(doc)))


def truncate(text: str, max_chars: int = 3000) -> str:
    """Truncate text with ellipsis marker."""
    if len(text) > max_chars:
        return text[:max_chars] + " ...[truncated]"
    return text
