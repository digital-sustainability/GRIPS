"""
Development-only endpoints — mounted under /dev in main.py.

These endpoints expose internal pipeline state for local testing and must not
be included in production deployments.
"""

import time
import traceback
from pathlib import Path

from fastapi import APIRouter, HTTPException

from shared.logging_config import get_logger
from shared.schemas import EnrichImageTablesRequest

logger = get_logger("dev-routes")

router = APIRouter(prefix="/dev", tags=["dev"])


@router.get("/ping-embedder")
async def ping_embedder() -> dict:
    """Send a single test embedding request and return diagnostics.

    Returns provider config, response shape, first 8 dimensions, and any error detail.
    """
    from config import EMBEDDING_MODEL
    from shared.exceptions import EmbeddingError, EmbeddingTimeoutError, EmbeddingNetworkError

    info: dict = {
        "provider": "openrouter",
        "model": EMBEDDING_MODEL,
        "base_url": "https://openrouter.ai/api/v1/embeddings",
        "ok": False,
        "error": None,
        "error_type": None,
        "dimensions": None,
        "vector_preview": None,
        "latency_ms": None,
    }

    try:
        from shared.embedder import embed_query
        t0 = time.perf_counter()
        vec = embed_query("embedding connectivity test")
        info["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        info["ok"] = True
        info["dimensions"] = len(vec)
        info["vector_preview"] = [round(v, 6) for v in vec[:8]]
        logger.info("ping-embedder OK — openrouter/%s, dims=%d, latency=%dms",
                    EMBEDDING_MODEL, len(vec), info["latency_ms"])
    except EmbeddingTimeoutError as e:
        info["error"] = str(e)
        info["error_type"] = "timeout"
        logger.error("ping-embedder timeout: %s", e)
    except EmbeddingNetworkError as e:
        info["error"] = str(e)
        info["error_type"] = "network"
        logger.error("ping-embedder network error: %s", e)
    except EmbeddingError as e:
        info["error"] = str(e)
        info["error_type"] = "embedding"
        logger.error("ping-embedder embedding error: %s", e)
    except Exception as e:
        info["error"] = str(e)
        info["error_type"] = type(e).__name__
        info["traceback"] = traceback.format_exc()
        logger.error("ping-embedder unexpected error: %s\n%s", e, info["traceback"])

    return info


@router.post("/inspect-pdf")
async def inspect_pdf(body: dict) -> dict:
    """Parse a local PDF and return all chunks for inspection.

    Body:
        path:           Absolute path to a PDF file on the server filesystem
        strategy:       (optional) "docling" | "pypdf" | "llm" — overrides PDF_PARSER_STRATEGY
        max_tokens:     (optional) max tokens per chunk, default 1000
        overlap_tokens: (optional) overlap between tiktoken sub-chunks, default 100
    """
    import tiktoken
    from shared.pdf_parsers import get_parser
    from config import TOKENIZER_ENCODING

    pdf_path = body.get("path")
    if not pdf_path:
        raise HTTPException(status_code=422, detail="'path' is required")

    from config import BASE_DIR
    p = Path(str(pdf_path)).expanduser().resolve()
    try:
        p.relative_to(BASE_DIR)
    except ValueError:
        raise HTTPException(status_code=403, detail="Path outside project directory is not allowed")
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {p}")
    if p.suffix.lower() != ".pdf":
        raise HTTPException(status_code=422, detail="Only PDF files are supported")

    strategy = body.get("strategy") or None
    try:
        max_tokens = int(body.get("max_tokens", 1000))
        overlap_tokens = int(body.get("overlap_tokens", 100))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="'max_tokens' and 'overlap_tokens' must be integers")
    if not 1 <= max_tokens <= 20000:
        raise HTTPException(status_code=422, detail="'max_tokens' must be between 1 and 20000")
    if not 0 <= overlap_tokens < max_tokens:
        raise HTTPException(status_code=422, detail="'overlap_tokens' must be >= 0 and smaller than 'max_tokens'")

    elements = get_parser(strategy).parse(p, max_tokens=max_tokens, overlap_tokens=overlap_tokens)

    enc = tiktoken.get_encoding(TOKENIZER_ENCODING)
    chunks = [
        {
            "index": i,
            "element_type": el.element_type,
            "page_number": el.page_number,
            "section_heading": el.section_heading,
            "is_standalone_table": el.is_standalone_table,
            "token_count": len(enc.encode(el.text, disallowed_special=())),
            "text": el.text,
            "metadata": el.metadata,
        }
        for i, el in enumerate(elements)
    ]

    return {
        "file": p.name,
        "parser": strategy or "default",
        "total_chunks": len(chunks),
        "max_tokens": max_tokens,
        "overlap_tokens": overlap_tokens,
        "chunks": chunks,
    }


@router.post("/enrich-image-tables")
async def enrich_image_tables(request: EnrichImageTablesRequest) -> dict:
    """Scan OpenSearch for image table chunks and replace broken markdown with a
    vision LLM description, then re-embed and update in place.

    Use dry_run=true to preview descriptions without writing anything.
    Use docpath to narrow enrichment to a specific uploaded PDF (pdf_rag only).
    """
    from shared.opensearch_utils import get_client
    from shared.image_table_enricher import enrich_index

    client = get_client()
    results: dict = {"updated": 0, "skipped": 0, "failed": 0, "details": []}
    for index_name in request.indices:
        enrich_index(client, index_name, request.docpath, request.dry_run, results)
    return results


