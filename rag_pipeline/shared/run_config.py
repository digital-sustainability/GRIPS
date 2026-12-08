"""
Run-scoped configuration context.

Before a pipeline run starts, call set_overrides(request.overrides).
Any function in the call tree — sync or async — can then call
resolve(key, default) to get the effective value for that run.

Uses contextvars.ContextVar so that concurrent pipeline runs
never interfere with each other (each asyncio task copies the
parent context, so the overrides are naturally scoped to one run).

Usage in a pipeline function:
    from shared.run_config import resolve
    from config import MAX_STATEMENT_PAIRS

    n = resolve("max_statement_pairs", MAX_STATEMENT_PAIRS)
"""
from __future__ import annotations

from contextvars import ContextVar
from typing import Any

_overrides: ContextVar[dict | None] = ContextVar("pipeline_overrides", default=None)
_analysis_id: ContextVar[int] = ContextVar("pipeline_analysis_id", default=0)


def set_overrides(overrides: dict | None) -> None:
    """Set per-run overrides at the start of a pipeline run."""
    _overrides.set(overrides or {})


def get_overrides() -> dict:
    """Return the full overrides dict for the current run (e.g. to forward to a sub-process)."""
    return _overrides.get() or {}


def resolve(key: str, default: int | str | bool | float ) -> None | int | str | bool | Any:
    """Return the per-run override for *key*, falling back to *default*."""
    val = get_overrides().get(key)
    return val if val is not None else default


def set_analysis_id(analysis_id: int) -> None:
    """Set the analysis_id for the current pipeline run."""
    _analysis_id.set(analysis_id)


def get_analysis_id() -> int:
    """Return the analysis_id for the current pipeline run."""
    return _analysis_id.get()
