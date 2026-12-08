"""
Persistent global token counter — survives across sessions, days, and months.

Stores counts in data/token_usage.json.  Thread-safe via a file lock.

Schema:
    {
        "total":    {"input": int, "output": int, "cached": int, "cache_write": int},
        "by_model": {"<model>": {"input": int, "output": int, "cached": int, "cache_write": int}, ...},
        "by_day":   {"YYYY-MM-DD": {"input": int, "output": int, "cached": int, "cache_write": int}, ...},
        "by_month": {"YYYY-MM":   {"input": int, "output": int, "cached": int, "cache_write": int}, ...}
    }

Usage:
    from shared.token_counter import record_tokens, read_totals
    record_tokens("claude-haiku-4-5-20251001", input_tokens=120, output_tokens=40)
    totals = read_totals()
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import TypedDict

try:
    import fcntl
except ImportError:  # non-POSIX platforms — fall back to thread lock only
    fcntl = None  # type: ignore[assignment]

_lock = threading.Lock()


class _Counts(TypedDict):
    input: int
    output: int
    cached: int
    cache_write: int
    cost_usd: float


class TokenTotals(TypedDict):
    total: _Counts
    by_model: dict[str, _Counts]
    by_day: dict[str, _Counts]
    by_month: dict[str, _Counts]


def _db_path() -> Path:
    from config import BASE_DIR

    path = BASE_DIR / "data" / "token_usage.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _empty_counts() -> _Counts:
    return {"input": 0, "output": 0, "cached": 0, "cache_write": 0, "cost_usd": 0.0}


def _empty() -> TokenTotals:
    return {"total": _empty_counts(), "by_model": {}, "by_day": {}, "by_month": {}}


def _load(path: Path) -> TokenTotals:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return _empty()


def _add(bucket: _Counts, inp: int, out: int, cached: int, cache_write: int, cost_usd: float = 0.0) -> None:
    bucket["input"] += inp
    bucket["output"] += out
    bucket.setdefault("cached", 0)
    bucket["cached"] += cached
    bucket.setdefault("cache_write", 0)
    bucket["cache_write"] += cache_write
    bucket.setdefault("cost_usd", 0.0)
    bucket["cost_usd"] += cost_usd


def record_tokens(
    model: str,
    *,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
    cache_write_tokens: int = 0,
    cost_usd: float = 0.0,
) -> None:
    """Add tokens to every bucket atomically."""
    now = datetime.now()
    day = now.strftime("%Y-%m-%d")
    month = now.strftime("%Y-%m")

    with _lock:
        path = _db_path()
        # fcntl lock serializes coordinator + MCP server processes writing the same file
        with open(path, "a+", encoding="utf-8") as f:
            if fcntl is not None:
                fcntl.flock(f, fcntl.LOCK_EX)
            try:
                f.seek(0)
                raw = f.read()
                try:
                    data = json.loads(raw) if raw.strip() else _empty()
                except json.JSONDecodeError:
                    data = _empty()

                _add(data["total"], input_tokens, output_tokens, cached_tokens, cache_write_tokens, cost_usd)

                data["by_model"].setdefault(model, _empty_counts())
                _add(data["by_model"][model], input_tokens, output_tokens, cached_tokens, cache_write_tokens, cost_usd)

                data["by_day"].setdefault(day, _empty_counts())
                _add(data["by_day"][day], input_tokens, output_tokens, cached_tokens, cache_write_tokens, cost_usd)

                data["by_month"].setdefault(month, _empty_counts())
                _add(data["by_month"][month], input_tokens, output_tokens, cached_tokens, cache_write_tokens, cost_usd)

                f.seek(0)
                f.truncate()
                f.write(json.dumps(data, indent=2, ensure_ascii=False))
            finally:
                if fcntl is not None:
                    fcntl.flock(f, fcntl.LOCK_UN)


def read_totals() -> TokenTotals:
    """Return the current persisted totals (read-only)."""
    with _lock:
        return _load(_db_path())
