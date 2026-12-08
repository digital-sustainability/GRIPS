"""
Centralised logging setup for all MCP servers and the coordinator.

Usage in any server/module:
    from shared.logging_config import get_logger, log_tool

    logger = get_logger("internal-rag")

    @mcp.tool()
    @log_tool(logger)
    def my_tool(x: str) -> dict:
        ...

Log level is controlled by LOG_LEVEL in .env (DEBUG | INFO | WARNING | ERROR).
Tool inputs/outputs are logged at DEBUG level.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import sys
from typing import Any


# ── Formatter ─────────────────────────────────────────────────────────────────


class _ColourFormatter(logging.Formatter):
    """Adds ANSI colour codes per log level for terminal readability."""

    _COLOURS = {
        logging.DEBUG: "\033[36m",  # cyan
        logging.INFO: "\033[32m",  # green
        logging.WARNING: "\033[33m",  # yellow
        logging.ERROR: "\033[31m",  # red
        logging.CRITICAL: "\033[35m",  # magenta
    }
    _RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        colour = self._COLOURS.get(record.levelno, "")
        levelname = f"{record.levelname:<8}"
        name = f"{record.name:<19}"
        asctime = self.formatTime(record, datefmt="%H:%M:%S")
        line = f"{colour}[{levelname}]{self._RESET} {asctime} │ {name} │ {record.getMessage()}"
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


# ── Root setup ────────────────────────────────────────────────────────────────

_configured = False


_handler: logging.Handler | None = None


def _configure_root() -> None:
    """
    Set up a single shared handler on the root logger at WARNING.
    Third-party libraries inherit WARNING and stay quiet.
    Our named loggers are set individually in get_logger().
    """
    global _configured, _handler
    if _configured:
        return
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(_ColourFormatter())
    _handler.setLevel(logging.DEBUG)  # handler itself never filters — loggers decide

    root = logging.getLogger()
    root.setLevel(logging.WARNING)  # third-party libraries: WARNING and above only
    root.handlers.clear()
    root.addHandler(_handler)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    """
    Return a named logger scoped to our codebase.
    Its level is set to LOG_LEVEL from config/.env, so our DEBUG messages
    appear while third-party libraries stay at WARNING.
    """
    try:
        from config import LOG_LEVEL
    except ImportError:
        LOG_LEVEL = "INFO"

    _configure_root()
    logger = logging.getLogger(name)
    logger.setLevel(LOG_LEVEL)
    logger.propagate = True  # messages flow up to the root handler
    return logger


# ── Tool logging decorator ────────────────────────────────────────────────────


def log_tool(logger: logging.Logger, max_chars: int | None = None):
    """
    Decorator that logs tool name, inputs, and output at DEBUG level.

    Place BELOW @mcp.tool() so fastmcp sees the original function signature:

        @mcp.tool()
        @log_tool(logger)
        def my_tool(x: str) -> dict: ...
    """

    def decorator(func):
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            _log_input(logger, func.__name__, kwargs)
            result = await func(*args, **kwargs)
            _log_output(logger, func.__name__, result, max_chars)
            return result

        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            _log_input(logger, func.__name__, kwargs)
            result = func(*args, **kwargs)
            _log_output(logger, func.__name__, result, max_chars)
            return result

        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper

    return decorator


# ── Helpers ───────────────────────────────────────────────────────────────────


def _log_input(logger: logging.Logger, name: str, kwargs: dict) -> None:
    try:
        from config import LOG_MAX_OUTPUT_CHARS

        limit = LOG_MAX_OUTPUT_CHARS
    except ImportError:
        limit = 800
    try:
        payload = json.dumps(kwargs, default=str, ensure_ascii=False)
    except Exception:
        payload = str(kwargs)
    if len(payload) > limit:
        payload = payload[:limit] + f" …[truncated, {len(payload)} total chars]"
    logger.debug("→ CALL  %-30s  INPUT : %s", name, payload)


def _log_output(
    logger: logging.Logger, name: str, result: Any, max_chars: int | None
) -> None:
    try:
        from config import LOG_MAX_OUTPUT_CHARS

        limit = max_chars or LOG_MAX_OUTPUT_CHARS
    except ImportError:
        limit = max_chars or 800

    try:
        text = json.dumps(result, default=str, ensure_ascii=False)
    except Exception:
        text = str(result)

    truncated = text[:limit] + " …[truncated]" if len(text) > limit else text
    logger.debug("← DONE  %-30s  OUTPUT: %s", name, truncated)
