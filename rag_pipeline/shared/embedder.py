"""
OpenRouter embedder with Phoenix Arize tracing.

All embedding calls go through OpenRouter's /api/v1/embeddings endpoint
(OpenAI-compatible). Set EMBEDDING_MODEL and OPENROUTER_API_KEY in .env.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Generator

import httpx
import numpy as np
from openinference.semconv.trace import SpanAttributes

from shared.logging_config import get_logger
from shared.phoenix_setup import get_tracer
from shared.tracing import traced
from shared.exceptions import (
    EmbeddingError,
    EmbeddingTimeoutError,
    EmbeddingNetworkError,
)
from opentelemetry import trace

logger = get_logger("embedder")

_tracer = get_tracer("embedder")

EMBED_BATCH_SIZE = 32
BATCH_TIMEOUT = 60.0


def build_embed_text(doc: dict) -> str:
    """Build the string to embed for a document chunk.

    Prepends section heading and a "Table:" marker when available so the kNN
    vector captures structural context in addition to content.
    The stored `text` field is left unchanged — BM25 always uses raw text.

    Controlled by EMBED_HEADING_PREFIX in config.py (set False to embed raw text,
    useful for A/B comparison).
    """
    from config import EMBED_HEADING_PREFIX
    base_text = doc.get("cleaned_text") or doc["text"]

    if not EMBED_HEADING_PREFIX:
        return base_text

    heading = (doc.get("section_heading") or "").strip()
    is_table = doc.get("element_type") == "table"
    text = base_text

    prefix_parts: list[str] = []
    if is_table:
        prefix_parts.append("Table:")
    if heading:
        prefix_parts.append(heading)

    if not prefix_parts:
        return text
    return "\n\n".join(prefix_parts + [text])


# ── Tracing helpers ──────────────────────────────────────────────────────────


@contextmanager
def _batch_span(
    batch_num: int, total_batches: int, batch_size: int, parent_ctx=None
) -> Generator:
    from config import EMBEDDING_MODEL

    with _tracer.start_as_current_span(
        f"openrouter_embed_batch_{batch_num}", context=parent_ctx
    ) as span:
        span.set_attribute(SpanAttributes.OPENINFERENCE_SPAN_KIND, "EMBEDDING")
        span.set_attribute(SpanAttributes.LLM_MODEL_NAME, EMBEDDING_MODEL)
        span.set_attribute("embedding.provider", "openrouter")
        span.set_attribute("embedding.batch_num", batch_num)
        span.set_attribute("embedding.batch_size", batch_size)
        span.set_attribute("embedding.total_batches", total_batches)
        yield span


def _span_ok(span: trace.Span, vectors: int) -> None:
    span.set_attribute("embedding.vectors_returned", vectors)
    span.set_attribute(SpanAttributes.OUTPUT_VALUE, f"{vectors} vectors from openrouter")


def _span_error(span: trace.Span, message: str) -> None:
    span.set_attribute("error", True)
    span.set_attribute("error.message", message)


def _batch_info(texts: list[str], batch_start: int) -> tuple[list[str], int, int]:
    batch = texts[batch_start : batch_start + EMBED_BATCH_SIZE]
    batch_num = batch_start // EMBED_BATCH_SIZE + 1
    total_batches = (len(texts) + EMBED_BATCH_SIZE - 1) // EMBED_BATCH_SIZE
    return batch, batch_num, total_batches


# ── Public API ────────────────────────────────────────────────────────────────


@traced(
    "embed_query",
    kind="EMBEDDING",
    tracer="embedder",
    input=lambda ba: ba["text"][:500],
    output=lambda r: f"vector[{len(r)}]",
)
def embed_query(
    text: str, parent_span: trace.Span | None = None, *, __span__=None
) -> list[float]:
    """Embed a single query text."""
    if __span__:
        __span__.set_attribute("embedding.provider", "openrouter")

    result = _openrouter_embed([text])[0]

    if __span__:
        __span__.set_attribute("embedding.dimensions", len(result))
    return result


@traced(
    "embed_documents",
    kind="EMBEDDING",
    tracer="embedder",
    input=lambda ba: f"{len(ba['texts'])} documents, total {sum(len(t) for t in ba['texts'])} chars",
    output=lambda r: f"{len(r)} vectors[{len(r[0]) if r else 0}]",
)
def embed_documents(
    texts: list[str], parent_span: trace.Span | None = None, *, __span__=None
) -> list[list[float]]:
    """Embed multiple documents."""
    if not texts:
        return []

    if __span__:
        __span__.set_attribute("embedding.provider", "openrouter")
        __span__.set_attribute("embedding.document_count", len(texts))

    result = _openrouter_embed(texts)

    dims = len(result[0]) if result else 0
    if __span__:
        __span__.set_attribute("embedding.dimensions", dims)
    return result


def cosine_similarity(
    vec1: list[float] | np.ndarray, vec2: list[float] | np.ndarray
) -> float:
    """Compute cosine similarity between two embedding vectors."""
    v1 = np.asarray(vec1)
    v2 = np.asarray(vec2)
    norm = np.linalg.norm(v1) * np.linalg.norm(v2)
    return float(np.dot(v1, v2) / norm) if norm > 0 else 0.0


def warm_up() -> None:
    """No-op: OpenRouter embeddings require no warm-up."""
    from config import EMBEDDING_MODEL
    logger.info("Embedding provider openrouter/%s — no warm-up needed.", EMBEDDING_MODEL)


# ── OpenRouter ────────────────────────────────────────────────────────────────


def _openrouter_embed(texts: list[str]) -> list[list[float]]:
    from config import OPENROUTER_API_KEY, EMBEDDING_MODEL

    all_embeddings: list[list[float]] = []

    for batch_start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch, batch_num, total_batches = _batch_info(texts, batch_start)

        with _batch_span(batch_num, total_batches, len(batch)) as span:
            try:
                resp = httpx.post(
                    "https://openrouter.ai/api/v1/embeddings",
                    headers={
                        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={"model": EMBEDDING_MODEL, "input": batch},
                    timeout=BATCH_TIMEOUT,
                )
                resp.raise_for_status()
                data = resp.json()

                usage = data.get("usage", {})
                if usage:
                    span.set_attribute(SpanAttributes.LLM_TOKEN_COUNT_PROMPT, usage.get("prompt_tokens", 0))
                    span.set_attribute(SpanAttributes.LLM_TOKEN_COUNT_TOTAL, usage.get("total_tokens", 0))

                sorted_items = sorted(data["data"], key=lambda x: x["index"])
                embeddings = [item["embedding"] for item in sorted_items]
                all_embeddings.extend(embeddings)
                _span_ok(span, len(embeddings))

            except httpx.ReadTimeout as e:
                logger.error("OpenRouter batch %d/%d timed out (%.0fs)", batch_num, total_batches, BATCH_TIMEOUT)
                _span_error(span, f"timeout after {BATCH_TIMEOUT}s")
                raise EmbeddingTimeoutError(f"OpenRouter batch {batch_num}/{total_batches} timeout") from e

            except httpx.HTTPStatusError as e:
                logger.error("OpenRouter HTTP %d on batch %d/%d", e.response.status_code, batch_num, total_batches)
                _span_error(span, f"HTTP {e.response.status_code}")
                raise EmbeddingNetworkError(f"OpenRouter HTTP {e.response.status_code}") from e

            except httpx.RequestError as e:
                logger.error("OpenRouter network error batch %d/%d: %s", batch_num, total_batches, e)
                _span_error(span, str(e))
                raise EmbeddingNetworkError(f"OpenRouter connection failed: {e}") from e

            except (KeyError, ValueError) as e:
                logger.error(
                    "OpenRouter parse error batch %d/%d: %s — full response: %s",
                    batch_num, total_batches, e, data,
                )
                _span_error(span, str(e))
                raise EmbeddingError(f"Invalid OpenRouter response: {e}") from e

    return all_embeddings
