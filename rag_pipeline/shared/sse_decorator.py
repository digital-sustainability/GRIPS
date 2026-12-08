"""
SSE step decorator: emit step_start / step_complete events around pipeline functions.

Mirrors the @traced decorator pattern in shared/tracing.py.
The active SSE queue is read from the ContextVar in sse_context — no queue
reference needs to be threaded through function signatures.

Usage:
    from shared.sse_decorator import sse_step

    @sse_step(
        "retrieval",
        before="Starting RAG retrieval…",
        after=lambda r: f"Retrieved {len(r.chunks)} chunks",
        after_data=lambda r: {"chunk_count": len(r.chunks)},
    )
    async def _retrieve_and_merge(request): ...

    # Dynamic before message using bound args:
    @sse_step(
        "verification",
        before=lambda ba: f"Verifying {len(ba['pairs'])} pairs…",
        after=lambda r: f"Verified {len(r[0])} statements",
    )
    async def _step_verify(prompt, pairs, ...): ...

    # Imperative mid-function push via __sse__ injection:
    async def _step_extract(prompt, ..., *, __sse__=None):
        for retry in range(max_retries):
            emit_sse("progress", f"Retry {retry}…", step="extraction")
            ...

    # Or just call emit_sse() directly — no parameter needed:
    from shared.sse_context import emit_sse
    emit_sse("progress", "Retrying…", step="extraction")

Decorator order with @traced: @sse_step should be the outer decorator so SSE
events wrap the OTel span:
    @sse_step(...)   # outer — emits step_start, then calls into @traced wrapper
    @traced(...)     # inner — starts span, calls real function, ends span
    async def _fn(...): ...
"""
from __future__ import annotations

import asyncio
import functools
import inspect
from typing import Any, Callable

from shared.sse_context import emit_sse, get_sse_queue


def sse_step(
    step_name: str,
    *,
    before: str | Callable[[dict], str],
    after: str | Callable[[Any], str],
    after_data: Callable[[Any], dict] | None = None,
) -> Callable:
    """
    Decorator factory that emits SSE events before and after a pipeline step.

    Args:
        step_name:  The "step" field in SSE payloads (e.g. "retrieval").
        before:     Static string or callable(bound_args_dict) -> str.
                    Emitted as a step_start event before the function runs.
        after:      Static string or callable(return_value) -> str.
                    Emitted as a step_complete event after the function returns.
        after_data: Optional callable(return_value) -> dict for the data payload
                    of the step_complete event.

    The decorator is a transparent pass-through when no SSE queue is active
    (i.e. when called from the non-streaming run_pipeline path).

    If the decorated function declares a ``__sse__`` keyword parameter, the
    active asyncio.Queue is injected so the function can push mid-step events
    imperatively. Prefer calling emit_sse() directly instead.
    """

    def decorator(fn: Callable) -> Callable:
        sig = inspect.signature(fn)
        wants_sse = "__sse__" in sig.parameters
        is_async = inspect.iscoroutinefunction(fn)

        def _resolve_before(ba: dict) -> str:
            return before(ba) if callable(before) else before

        def _resolve_after(result: Any) -> str:
            return after(result) if callable(after) else after

        def _resolve_after_data(result: Any) -> dict | None:
            if after_data is None:
                return None
            try:
                return after_data(result)
            except Exception:
                return None

        if is_async:

            @functools.wraps(fn)
            async def async_wrapper(*args, **kwargs):
                q = get_sse_queue()

                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                ba = dict(bound.arguments)

                emit_sse("step_start", _resolve_before(ba), step=step_name)

                try:
                    if wants_sse:
                        ba["__sse__"] = q
                        bound.arguments.update(ba)
                        result = await fn(*bound.args, **bound.kwargs)
                    else:
                        result = await fn(*args, **kwargs)
                except Exception as exc:
                    emit_sse("error", str(exc), step=step_name)
                    raise

                emit_sse(
                    "step_complete",
                    _resolve_after(result),
                    step=step_name,
                    data=_resolve_after_data(result),
                )
                return result

            return async_wrapper

        else:

            @functools.wraps(fn)
            def sync_wrapper(*args, **kwargs):
                q = get_sse_queue()

                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                ba = dict(bound.arguments)

                emit_sse("step_start", _resolve_before(ba), step=step_name)

                try:
                    if wants_sse:
                        ba["__sse__"] = q
                        bound.arguments.update(ba)
                        result = fn(*bound.args, **bound.kwargs)
                    else:
                        result = fn(*args, **kwargs)
                except Exception as exc:
                    emit_sse("error", str(exc), step=step_name)
                    raise

                emit_sse(
                    "step_complete",
                    _resolve_after(result),
                    step=step_name,
                    data=_resolve_after_data(result),
                )
                return result

            return sync_wrapper

    return decorator
