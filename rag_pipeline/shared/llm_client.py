"""
OpenRouter LLM client with Phoenix Arize tracing.

All LLM calls go through OpenRouter via the OpenAI SDK.
Model strings use the OpenRouter format, e.g. "anthropic/claude-haiku-4-5".

Usage:
    from shared.llm_client import complete, complete_async

    text = complete(
        model=COORDINATOR_MODEL,
        system="You are ...",
        messages=[{"role": "user", "content": "..."}],
        max_tokens=200,
    )
    text = await complete_async(model=..., system=..., messages=[...], max_tokens=...)
"""

from __future__ import annotations

import contextvars
import threading
from dataclasses import dataclass
from typing import Any

from opentelemetry import trace
from openinference.semconv.trace import SpanAttributes

from shared.logging_config import get_logger
from shared.tracing import traced

logger = get_logger("llm-client")


# ── Per-run counters (reset at the start of each pipeline run) ────────────────

_call_count: int = 0


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cache_write_tokens: int = 0
    reasoning_tokens: int = 0
    cost_usd: float = 0.0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


_token_usage = TokenUsage()


def reset_call_count() -> None:
    """Reset the per-run LLM call counter and token usage accumulators."""
    global _call_count, _token_usage
    _call_count = 0
    _token_usage = TokenUsage()


def get_call_count() -> int:
    """Return the number of LLM calls made since the last reset."""
    return _call_count


def get_token_usage() -> TokenUsage:
    """Return accumulated input/output token counts since the last reset."""
    return _token_usage


def _accumulate(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
    cache_write_tokens: int = 0,
    reasoning_tokens: int = 0,
    cost_usd: float = 0.0,
) -> None:
    _token_usage.input_tokens += input_tokens
    _token_usage.output_tokens += output_tokens
    _token_usage.cached_tokens += cached_tokens
    _token_usage.cache_write_tokens += cache_write_tokens
    _token_usage.reasoning_tokens += reasoning_tokens
    _token_usage.cost_usd += cost_usd
    from shared.token_counter import record_tokens

    record_tokens(
        model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        cache_write_tokens=cache_write_tokens,
        cost_usd=cost_usd,
    )


# ── Module-level client singletons ────────────────────────────────────────────

_clients: dict = {}
_clients_lock = threading.Lock()


def _get_openrouter_client():
    if "openrouter" not in _clients:
        from openai import OpenAI
        from config import OPENROUTER_API_KEY
        with _clients_lock:
            if "openrouter" not in _clients:
                _clients["openrouter"] = OpenAI(
                    base_url="https://openrouter.ai/api/v1",
                    api_key=OPENROUTER_API_KEY,
                )
    return _clients["openrouter"]


def _get_openrouter_async_client():
    if "openrouter_async" not in _clients:
        from openai import AsyncOpenAI
        from config import OPENROUTER_API_KEY
        with _clients_lock:
            if "openrouter_async" not in _clients:
                _clients["openrouter_async"] = AsyncOpenAI(
                    base_url="https://openrouter.ai/api/v1",
                    api_key=OPENROUTER_API_KEY,
                )
    return _clients["openrouter_async"]


# ── OTel span helpers ────────────────────────────────────────────────────────


def _set_llm_span_input(
    span: trace.Span,
    model: str,
    system: str,
    messages: list[dict],
    max_tokens: int | None,
) -> None:
    span.set_attribute(SpanAttributes.LLM_MODEL_NAME, model)
    span.set_attribute("llm.provider", "openrouter")
    if max_tokens is not None:
        span.set_attribute("llm.max_tokens", max_tokens)

    idx = 0
    if system:
        span.set_attribute(f"llm.input_messages.{idx}.message.role", "system")
        span.set_attribute(
            f"llm.input_messages.{idx}.message.content", _truncate(system)
        )
        idx += 1
    for msg in messages:
        span.set_attribute(
            f"llm.input_messages.{idx}.message.role", msg.get("role", "user")
        )
        span.set_attribute(
            f"llm.input_messages.{idx}.message.content",
            _truncate(msg.get("content", "")),
        )
        idx += 1


def _set_llm_span_output(
    span: trace.Span,
    text: str,
    input_tokens: int,
    output_tokens: int,
) -> None:
    span.set_attribute("llm.output_messages.0.message.role", "assistant")
    span.set_attribute(
        "llm.output_messages.0.message.content", _truncate(text)
    )
    span.set_attribute(SpanAttributes.LLM_TOKEN_COUNT_PROMPT, input_tokens)
    span.set_attribute(SpanAttributes.LLM_TOKEN_COUNT_COMPLETION, output_tokens)
    span.set_attribute(
        SpanAttributes.LLM_TOKEN_COUNT_TOTAL, input_tokens + output_tokens
    )


def _truncate(text: str | None, max_chars: int = 50000) -> str:
    if not text:
        return ""
    if len(text) > max_chars:
        return text[:max_chars] + " ...[truncated]"
    return text


def _build_cached_system_blocks(
    system: str, cached_context: str | None
) -> list[dict] | str | None:
    """Build the system value with optional cache_control block.

    Returns a list of content blocks when cached_context is provided (the
    knowledge blob is last so OpenRouter/Claude caches it), or the plain
    system string otherwise.
    """
    if cached_context:
        blocks: list[dict] = []
        if system:
            blocks.append({"type": "text", "text": system})
        blocks.append({
            "type": "text",
            "text": cached_context,
            "cache_control": {"type": "ephemeral"},
        })
        return blocks
    return system or None


# ── Sync ──────────────────────────────────────────────────────────────────────


@traced(
    "llm.openrouter",
    kind="LLM",
    tracer="llm-client",
)
def complete(
    model: str,
    *,
    messages: list[dict],
    system: str = "",
    max_tokens: int | None = None,
    cached_context: str | None = None,
    temperature: float | None = None,
    reasoning_effort: str | None = None,
    __span__= None,
) -> str:
    """Synchronous LLM completion via OpenRouter.

    Args:
        model: OpenRouter model ID (e.g. ``anthropic/claude-haiku-4-5``).
        messages: OpenAI-format message list (role/content dicts).
        system: Static instruction prepended to the conversation.
        max_tokens: Token cap for the completion; None lets the model decide.
        cached_context: Large stable text appended to the system message as a
            cache_control block (supported for Claude models via OpenRouter).

    Returns:
        The assistant's response text, stripped of leading/trailing whitespace.
    """
    global _call_count
    _call_count += 1

    _set_llm_span_input(__span__, model, system, messages, max_tokens)

    text, in_tok, out_tok, cached, cache_write, reasoning_tokens, cost = _openrouter_complete(
        model, messages=messages, system=system, max_tokens=max_tokens,
        cached_context=cached_context, temperature=temperature,
        reasoning_effort=reasoning_effort,
    )

    _set_llm_span_output(__span__, text, in_tok, out_tok)
    _accumulate(model, in_tok, out_tok, cached, cache_write, reasoning_tokens, cost)

    if not text:
        logger.warning("LLM returned empty response. Model: %s", model)
    return text


# ── Async ─────────────────────────────────────────────────────────────────────


@traced(
    "llm.openrouter",
    kind="LLM",
    tracer="llm-client",
)
async def complete_async(
    model: str,
    *,
    messages: list[dict],
    system: str = "",
    max_tokens: int | None = None,
    cached_context: str | None = None,
    temperature: float | None = None,
    reasoning_effort: str | None = None,
    __span__=None,
) -> str:
    """Async LLM completion via OpenRouter.

    Args:
        model: OpenRouter model ID (e.g. ``anthropic/claude-haiku-4-5``).
        messages: OpenAI-format message list (role/content dicts).
        system: Static instruction prepended to the conversation.
        max_tokens: Token cap for the completion; None lets the model decide.
        cached_context: Large stable text appended to the system message as a
            cache_control block (supported for Claude models via OpenRouter).

    Returns:
        The assistant's response text, stripped of leading/trailing whitespace.
    """
    global _call_count
    _call_count += 1

    _set_llm_span_input(__span__, model, system, messages, max_tokens)

    text, in_tok, out_tok, cached, cache_write, reasoning_tokens, cost = await _openrouter_complete_async(
        model, messages=messages, system=system, max_tokens=max_tokens,
        cached_context=cached_context, temperature=temperature,
        reasoning_effort=reasoning_effort,
    )

    _set_llm_span_output(__span__, text, in_tok, out_tok)
    _accumulate(model, in_tok, out_tok, cached, cache_write, reasoning_tokens, cost)
    return text


# ── OpenRouter ────────────────────────────────────────────────────────────────


def _log_usage(response: Any) -> tuple[int, int, int, int, int]:
    """Extract (in_tok, out_tok, cached, cache_write, reasoning_tokens) from a chat response object."""
    usage = getattr(response, "usage", None)
    in_tok = (getattr(usage, "prompt_tokens", None) or 0) if usage else 0
    out_tok = (getattr(usage, "completion_tokens", None) or 0) if usage else 0
    prompt_details = getattr(usage, "prompt_tokens_details", None) if usage else None
    cached = getattr(prompt_details, "cached_tokens", 0) or 0
    cache_write = getattr(prompt_details, "cache_write_tokens", 0) or 0
    completion_details = getattr(usage, "completion_tokens_details", None) if usage else None
    reasoning_tokens = getattr(completion_details, "reasoning_tokens", 0) or 0
    return in_tok, out_tok, cached, cache_write, reasoning_tokens


def _extract_openrouter_cost(response: Any, model: str) -> float:
    try:
        extra = getattr(response.usage, "model_extra", None) or {}
        if "cost" in extra:
            cost = extra["cost"]
            return float(cost) if cost is not None else 0.0
    except Exception:
        pass
    try:
        cost = response.usage.cost  # type: ignore[attr-defined]
        if cost is not None:
            return float(cost)
    except Exception:
        pass
    try:
        cost = response.model_dump().get("usage", {}).get("cost")
        if cost is not None:
            return float(cost)
    except Exception:
        pass
    logger.warning(
        "Could not extract OpenRouter cost for model=%s; usage=%s",
        model,
        getattr(response, "usage", None),
    )
    return 0.0


def _openrouter_complete(
    model: str, *, messages: list[dict], system: str, max_tokens: int | None,
    cached_context: str | None = None, temperature: float | None = None,
    reasoning_effort: str | None = None
) -> tuple[str, int, int, int, int, int, float]:
    sys_value = _build_cached_system_blocks(system, cached_context)
    if sys_value:
        sys_msg: list[dict] = [{"role": "system", "content": sys_value}]
    else:
        sys_msg = []
    full_messages = sys_msg + messages
    extra: dict = {"usage": {"include": True}}
    if reasoning_effort:
        logger.debug("Using reasoning effort: %s", reasoning_effort)
        extra["reasoning"] = {"effort": reasoning_effort}
    kwargs: dict = dict(
        model=model,
        messages=full_messages,
        extra_body=extra,
    )
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    if temperature is not None:
        kwargs["temperature"] = temperature
    response = _get_openrouter_client().chat.completions.create(**kwargs)

    in_tok, out_tok, cached, cache_write, reasoning_tokens = _log_usage(response)
    cost = _extract_openrouter_cost(response, model)
    msg = response.choices[0].message
    reasoning = getattr(msg, "reasoning", None) or getattr(msg, "reasoning_content", None)
    if reasoning:
        logger.debug("REASONING [%s]: %s", model, reasoning)
    text = msg.content

    if not text:
        logger.warning(
            "OpenRouter returned empty response. Response: %s", response,
        )
    return text, in_tok, out_tok, cached, cache_write, reasoning_tokens, cost


async def _openrouter_complete_async(
    model: str, *, messages: list[dict], system: str, max_tokens: int | None,
    cached_context: str | None = None, temperature: float | None = None,
    reasoning_effort: str | None = None,
) -> tuple[str, int, int, int, int, int, float]:
    sys_value = _build_cached_system_blocks(system, cached_context)
    if sys_value:
        sys_msg: list[dict] = [{"role": "system", "content": sys_value}]
    else:
        sys_msg = []
    full_messages = sys_msg + messages
    extra: dict = {"usage": {"include": True}}
    if reasoning_effort:
        extra["reasoning"] = {"effort": reasoning_effort}
    kwargs: dict = dict(
        model=model,
        messages=full_messages,
        extra_body=extra,
    )
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    if temperature is not None:
        kwargs["temperature"] = temperature
    response = await _get_openrouter_async_client().chat.completions.create(**kwargs)

    in_tok, out_tok, cached, cache_write, reasoning_tokens = _log_usage(response)
    cost = _extract_openrouter_cost(response, model)
    msg = response.choices[0].message
    reasoning = getattr(msg, "reasoning", None) or getattr(msg, "reasoning_content", None)
    if reasoning:
        logger.debug("REASONING [%s]: %s", model, reasoning)
    text = msg.content

    if not text:
        logger.warning(
            "OpenRouter returned empty response. Response: %s", response,
        )
    return text, in_tok, out_tok, cached, cache_write, reasoning_tokens, cost


# ── Vision (table image → text description) ───────────────────────────────────


def _build_vision_prompt(section_heading: str) -> str:
    context = f"Section: {section_heading}\n\n" if section_heading else ""
    return (
        f"Convert the procurement table in the provided text into a clean Markdown format.\n\n"
        f"Input:\n{context}\n\n"
        "Rules:\n"
        "1. Maintain the exact column headers and row labels found in the source.\n"
        "2. Ensure numerical values (percentages, currency, thresholds) are formatted exactly as written.\n"
        "3. For cells with multiple bullet points or line breaks, use HTML <br> tags within the Markdown cell to maintain the structure.\n"
        "4. Do not summarize, omit, or truncate any rows or columns. Every data point must be captured.\n"
        "5. Output ONLY the markdown table. Do not include introductory or concluding remarks (e.g., 'Here is the table...').\n"
        "6. Ensure the Markdown syntax is valid and columns are correctly aligned."
    )


def _read_image_b64(image_path: str) -> str | None:
    import base64
    import pathlib

    try:
        return base64.b64encode(pathlib.Path(image_path).read_bytes()).decode()
    except Exception as exc:
        logger.warning("Could not read table image '%s': %s", image_path, exc)
        return None


def describe_table_image(image_path: str, section_heading: str = "") -> str:
    """Call the OpenRouter vision endpoint to describe a table image.

    Returns the description string, or "" on any failure (caller keeps existing text).
    Controlled by VISION_MODEL and EMBED_IMAGE_TABLES in config.py.
    """
    from config import VISION_MODEL

    if not VISION_MODEL:
        return ""

    b64 = _read_image_b64(image_path)
    if b64 is None:
        return ""

    prompt = _build_vision_prompt(section_heading)

    try:
        return _openrouter_vision(VISION_MODEL, b64, prompt)
    except Exception as exc:
        logger.warning("Vision description failed for '%s': %s", image_path, exc)
        return ""


async def describe_table_image_async(image_path: str, section_heading: str = "") -> str:
    """Async version of describe_table_image for use in async enrichment pipelines."""
    import asyncio

    ctx = contextvars.copy_context()
    return await asyncio.get_running_loop().run_in_executor(
        None, lambda: ctx.run(describe_table_image, image_path, section_heading)
    )


def _openrouter_vision(model: str, b64: str, prompt: str) -> str:
    """Describe an image using the OpenRouter vision endpoint via httpx."""
    import httpx
    from config import OPENROUTER_API_KEY, VISION_MAX_TOKENS

    if "/" not in model:
        model = f"anthropic/{model}"

    payload = {
        "model": model,
        "max_tokens": VISION_MAX_TOKENS,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }],
    }
    resp = httpx.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json"},
        json=payload,
        timeout=60.0,
    )
    if not resp.is_success:
        raise httpx.HTTPStatusError(
            f"{resp.status_code} {resp.reason_phrase}: {resp.text}",
            request=resp.request,
            response=resp,
        )
    data = resp.json()
    usage = data.get("usage", {})
    if usage:
        _accumulate(model, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
    return data["choices"][0]["message"]["content"]
