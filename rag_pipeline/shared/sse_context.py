"""
SSE context: per-run queue for streaming Server-Sent Events.

Before a pipeline stream starts, call set_sse_queue(q) with a queue.Queue.
Any function in the call tree — sync or async — can then call emit_sse(...)
to push a formatted SSE string into that queue without holding a generator
reference.

Uses contextvars.ContextVar so that concurrent streaming runs never interfere
with each other (each asyncio task copies the parent context, so the queue is
naturally scoped to one run). asyncio.gather() subtasks also inherit the queue,
which is desirable for fine-grained progress reporting from parallel retrievers.

Uses queue.Queue (thread-safe) rather than asyncio.Queue so that sync functions
running in thread-pool executors can safely emit events.

Usage:
    from shared.sse_context import emit_sse

    emit_sse("progress", "Retrying query...", step="extraction")
"""
from __future__ import annotations

import json
import queue
from contextvars import ContextVar
from typing import Any

_sse_queue: ContextVar[queue.Queue | None] = ContextVar("sse_queue", default=None)


def set_sse_queue(q: queue.Queue) -> None:
    """Bind an SSE queue to the current asyncio task context."""
    _sse_queue.set(q)


def get_sse_queue() -> queue.Queue | None:
    """Return the SSE queue for the current run, or None if not streaming."""
    return _sse_queue.get()


def _format_sse(
    event_type: str,
    message: str,
    step: str | None = None,
    data: dict[str, Any] | None = None,
) -> str:
    """Format an SSE payload string."""
    payload: dict[str, Any] = {"type": event_type, "message": message}
    if step:
        payload["step"] = step
    if data:
        payload["data"] = data
    return f"data: {json.dumps(payload)}\n\n"


def emit_sse(
    event_type: str,
    message: str,
    step: str | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """
    Push a formatted SSE event onto the active run's queue.

    Safe to call from sync or async code anywhere in the call tree,
    including from thread-pool executor threads.
    No-op when no SSE queue is active (e.g. the non-streaming run_pipeline path).
    """
    q = _sse_queue.get()
    if q is not None:
        q.put_nowait(_format_sse(event_type, message, step=step, data=data))
