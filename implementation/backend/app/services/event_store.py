"""
In-memory event store for per-analysis SSE streams.

The background thread (producer) writes events via put().
The SSE endpoint (consumer) reads via get_generator().

Lifecycle:
  create(id)   — called in the request thread before the bg thread starts
  put(id, evt) — called from the bg thread as pipeline events arrive
  close(id)    — called in the bg thread's finally block to signal end of stream
  get_generator(id) — consumed by the SSE endpoint; cleans up after itself
"""
from __future__ import annotations

import json
import queue
import threading
from typing import Generator

_SENTINEL = object()  # signals end of stream

_stores: dict[int, queue.Queue] = {}
_cancel_events: dict[int, threading.Event] = {}
_lock = threading.Lock()


def create(analysis_id: int) -> None:
    """Create a new event queue and cancel signal. Call before starting the background thread."""
    with _lock:
        _stores[analysis_id] = queue.Queue()
        _cancel_events[analysis_id] = threading.Event()


def put(analysis_id: int, event: dict) -> None:
    """Enqueue an event. Thread-safe; called from the background thread."""
    with _lock:
        q = _stores.get(analysis_id)
    if q is not None:
        q.put(event)


def close(analysis_id: int) -> None:
    """Signal end of stream. Always call this (even on error) to unblock consumers."""
    with _lock:
        q = _stores.get(analysis_id)
        _cancel_events.pop(analysis_id, None)
    if q is not None:
        q.put(_SENTINEL)


def request_cancel(analysis_id: int) -> bool:
    """Signal the background thread to cancel. Returns False if no active stream."""
    with _lock:
        ev = _cancel_events.get(analysis_id)
    if ev is None:
        return False
    ev.set()
    return True


def is_cancelled(analysis_id: int) -> bool:
    """Check whether a cancel has been requested. Called from the background thread."""
    with _lock:
        ev = _cancel_events.get(analysis_id)
    return ev is not None and ev.is_set()


def get_generator(analysis_id: int, timeout: float = 1200.0) -> Generator[str, None, None]:
    """
    Sync generator that yields SSE-formatted strings.

    Blocks waiting for events; returns when the sentinel is received or
    after `timeout` seconds of inactivity (emits a timeout error event first).
    Removes the queue from the store when done.
    """
    with _lock:
        q = _stores.get(analysis_id)

    if q is None:
        yield f"data: {json.dumps({'type': 'error', 'message': 'No active stream for this analysis'})}\n\n"
        return

    try:
        while True:
            try:
                event = q.get(timeout=timeout)
            except queue.Empty:
                yield f"data: {json.dumps({'type': 'error', 'message': 'Stream timed out'})}\n\n"
                return

            if event is _SENTINEL:
                return

            yield f"data: {json.dumps(event)}\n\n"
    finally:
        with _lock:
            _stores.pop(analysis_id, None)
