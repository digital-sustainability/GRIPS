"""
PDF statement checker — step 1 of the PDF lane.

Cross-references the extracted statement against the RAG chunk it came from
using cosine similarity. PDFs skip PingChecker and SemanticChecker because
the source is already local and trusted.
"""

from __future__ import annotations
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[3]))

import numpy as np
from config import PDF_CHUNK_SIMILARITY_THRESHOLD
from shared.embedder import embed_query, embed_documents, cosine_similarity
from shared.logging_config import get_logger
from shared.tracing import traced
from shared.run_config import resolve

logger = get_logger("pdf-checker")


@traced(
    "checker.pdf_semantic.embed",
    kind="EMBEDDING",
    tracer="checker",
    input=lambda ba: ba["statement"][:400],
)
async def check_pdf_statement(
    statement: str,
    chunk_text: str,
    threshold: float | None = None,
    *,
    __span__=None,
) -> tuple[bool, str]:
    """Verify that a statement is semantically grounded in a PDF chunk.

    Args:
        statement: The claim to verify.
        chunk_text: The source chunk retrieved from the PDF index.
        threshold: Minimum cosine similarity to count as grounded; defaults to
            ``PDF_CHUNK_SIMILARITY_THRESHOLD`` from config (overridable per-run).

    Returns:
        Tuple of (grounded, chunk_text) — chunk_text is passed through so
        LLMChecker can reuse it without re-fetching from OpenSearch.
    """
    if threshold is None:
        threshold = resolve("pdf_chunk_similarity_threshold", PDF_CHUNK_SIMILARITY_THRESHOLD)
    from openinference.semconv.trace import SpanAttributes

    if not chunk_text.strip():
        return False, ""

    loop = asyncio.get_running_loop()
    stmt_emb: np.ndarray = np.array(
        await loop.run_in_executor(None, embed_query, statement, __span__)
    )
    chunk_emb: np.ndarray = np.array(
        (await loop.run_in_executor(None, embed_documents, [chunk_text], __span__))[0]
    )

    similarity: float = cosine_similarity(stmt_emb, chunk_emb)
    __span__.set_attribute("pdf.semantic.similarity", float(similarity))
    __span__.set_attribute(SpanAttributes.OUTPUT_VALUE, f"similarity={similarity:.4f}")

    logger.debug(
        "PDF statement semantic similarity: %.4f (threshold: %.4f)",
        similarity,
        threshold,
    )

    return similarity >= threshold, chunk_text
