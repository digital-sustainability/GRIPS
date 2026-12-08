"""
Step 2 of web lane — fetch page content and check semantic similarity with statement.

Results are cached in-memory by URL hash to avoid re-fetching the same page
across multiple statement pairs from the same source.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[3]))

import asyncio
import httpx
import numpy as np
from bs4 import BeautifulSoup
from config import SEMANTIC_SIMILARITY_THRESHOLD, HTTP_USER_AGENT
from shared.exceptions import NetworkError, VerificationError, EmbeddingError
from shared.embedder import cosine_similarity
from shared.logging_config import get_logger
from shared.tracing import traced
from shared.run_config import resolve

logger = get_logger("semantic-checker")

# Simple in-process page cache  {url: page_text}, capped to prevent memory leaks
_PAGE_CACHE_MAX = 500
_page_cache: dict[str, str] = {}


@traced(
    "checker.semantic.embed",
    kind="EMBEDDING",
    tracer="checker",
    input=lambda ba: ba["statement"][:400],
)
async def check_semantic_match(
    url: str,
    statement: str,
    threshold: float | None = None,
    *,
    __span__=None,
) -> tuple[bool, str, float]:
    """Fetch URL, extract visible text, and compute cosine similarity with the statement.

    Args:
        url: Web page to fetch and embed.
        statement: Claim to verify against the page content.
        threshold: Minimum cosine similarity to count as a match; defaults to
            ``SEMANTIC_SIMILARITY_THRESHOLD`` from config (overridable per-run).

    Returns:
        Tuple of (match, page_text, similarity) — page_text is passed through
        so LLMChecker can reuse the fetched content without a second HTTP call.
    """
    if threshold is None:
        threshold = resolve("semantic_similarity_threshold", SEMANTIC_SIMILARITY_THRESHOLD)
    from shared.embedder import embed_query, embed_documents
    from openinference.semconv.trace import SpanAttributes

    __span__.set_attribute("semantic.url", url)

    page_text = await _fetch_page_text(url)
    if not page_text:
        return False, "", 0.0

    try:
        loop = asyncio.get_running_loop()
        stmt_emb = np.array(await loop.run_in_executor(None, embed_query, statement, __span__))
        page_emb = np.array(
            (await loop.run_in_executor(None, embed_documents, [page_text[:4000]], __span__))[0]
        )

        sim = cosine_similarity(stmt_emb, page_emb)
        __span__.set_attribute("semantic.similarity", float(sim))
        __span__.set_attribute(SpanAttributes.OUTPUT_VALUE, f"similarity={sim:.4f}")
        return sim >= threshold, page_text, sim
    except (EmbeddingError, asyncio.TimeoutError) as e:
        raise VerificationError(f"Semantic check failed: {str(e)}") from e


async def _fetch_page_text(url: str) -> str:
    """
    Fetch and extract visible text from a URL (cached by URL string).
    """
    if url in _page_cache:
        return _page_cache[url]
    if len(_page_cache) >= _PAGE_CACHE_MAX:
        _page_cache.clear()

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=15.0) as client:
            response = await client.get(
                url, headers={"User-Agent": HTTP_USER_AGENT}
            )
            response.raise_for_status()

            content_type = response.headers.get("content-type", "")
            if "application/pdf" in content_type or url.lower().endswith(".pdf"):
                text = _extract_pdf_text(response.content)
            else:
                soup = BeautifulSoup(response.text, "html.parser")
                for tag in soup(["script", "style", "nav", "footer", "header"]):
                    tag.decompose()
                text = soup.get_text(separator=" ", strip=True)

            text = " ".join(text.split())[:8000]
            _page_cache[url] = text
            return text
    except httpx.HTTPStatusError as e:
        logger.error("Failed to fetch %s: HTTP %d", url, e.response.status_code)
        return ""
    except (httpx.RequestError, httpx.TimeoutException) as e:
        logger.error("Network error fetching %s: %s", url, str(e))
        return ""


def _extract_pdf_text(content: bytes) -> str:
    """Extract text from PDF bytes using pypdf."""
    import io
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages[:20]]
        return " ".join(pages)
    except Exception as e:
        logger.warning("PDF text extraction failed: %s", e)
        return ""
