"""
On-demand PDF indexer and retriever.

All user-uploaded PDFs share a single OpenSearch index ("pdf_rag") distinguished
by the `docpath` keyword field. Re-indexing a single file only touches that file's
documents.

Uses Docling's HybridChunker for structure-aware parsing and tiktoken-based chunking.
Hybrid search: BM25 + kNN via OpenSearch RRF pipeline.
"""

from __future__ import annotations
import asyncio
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[3]))

from config import (
    OPENSEARCH_PDF_INDEX,
    CHUNK_SIZE,
    CHUNK_OVERLAP,
    MIN_TOKENS_PER_CHUNK,
    OPENSEARCH_SEARCH_MODE,
)
from shared.path_utils import to_relative, to_absolute
from shared.embedder import embed_query, embed_documents
from shared.run_config import resolve
from shared.schemas import RagChunk, SourceType
from shared.logging_config import get_logger
from shared.tracing import traced, set_retrieval_documents
from shared.opensearch_utils import (
    get_client,
    wait_for_ready,
    ensure_index,
    ensure_pipeline,
    needs_reindex,
    hybrid_query,
    cosine_query,
    PIPELINE_NAME,
)
from shared.pdf_parsers import get_parser
from shared.exceptions import RAGRetrievalError, EmbeddingError

logger = get_logger("pdf-rag")

_EXTRA_FIELDS = {"docpath": {"type": "keyword"}}

_client = None


def _get_client():
    """Return a module-level cached OpenSearch client."""
    global _client
    if _client is None:
        _client = get_client()
        wait_for_ready(_client)
    return _client


@traced(
    "pdf_index",
    kind="CHAIN",
    tracer="pdf-rag",
    arg_attrs={"pdf.docpath": "docpath"},
)
async def index_pdf(docpath: str, sector_id: str = "", *, __span__=None) -> int:
    """Parse, chunk, embed and store a PDF in the shared pdf_rag index.

    Skips if already indexed with current embedding config.
    Re-indexes if embedding config changed.
    """
    abs_path = Path(docpath)
    if not abs_path.exists():
        raise FileNotFoundError(f"PDF not found: {docpath}")

    # Paths stored in OpenSearch are always repo-root-relative.
    rel_docpath = to_relative(docpath)

    client = _get_client()
    ensure_index(client, OPENSEARCH_PDF_INDEX, extra_fields=_EXTRA_FIELDS)
    ensure_pipeline(client)

    # Check if this PDF is already indexed with the current embedding config
    if not needs_reindex(client, OPENSEARCH_PDF_INDEX):
        count_resp = client.count(
            index=OPENSEARCH_PDF_INDEX,
            body={"query": {"term": {"docpath": rel_docpath}}},
        )
        if count_resp["count"] > 0:
            if __span__:
                __span__.set_attribute("pdf.skipped", True)
                __span__.set_attribute("pdf.chunks_indexed", count_resp["count"])
            return count_resp["count"]
    else:
        # Embedding config changed — delete this PDF's documents and re-index
        _delete_pdf_docs(client, rel_docpath)

    chunk_size = resolve("chunk_size", CHUNK_SIZE)
    chunk_overlap = resolve("chunk_overlap", CHUNK_OVERLAP)
    min_tokens = resolve("min_tokens_per_chunk", MIN_TOKENS_PER_CHUNK)

    elements = get_parser().parse(abs_path, max_tokens=chunk_size, overlap_tokens=chunk_overlap, min_tokens=min_tokens)
    if not elements:
        if __span__:
            __span__.set_attribute("pdf.chunks_indexed", 0)
        return 0

    docs: list[dict] = []
    for el in elements:
        if not el.text.strip():
            continue
        docs.append({
            "text": el.text,
            "cleaned_text": el.cleaned_text,
            "docpath": rel_docpath,
            "source": rel_docpath,
            "sector_id": sector_id,
            "page_number": el.page_number,
            "section_heading": el.section_heading or "",
            "element_type": el.element_type,
            "is_image_table": el.is_image_table,
            "metadata": el.metadata,
        })

    if not docs:
        if __span__:
            __span__.set_attribute("pdf.chunks_indexed", 0)
        return 0

    await _enrich_image_table_docs(docs)
    n = _bulk_index(client, docs, rel_docpath)
    if __span__:
        __span__.set_attribute("pdf.chunks_indexed", n)
    return n


@traced(
    "pdf_query",
    kind="RETRIEVER",
    tracer="pdf-rag",
    input="query_text",
    arg_attrs={"retrieval.top_k": "topk", "pdf.docpath": "docpath"},
)
async def query_pdf(query_text: str, topk: int, docpath: str, search_mode: str = OPENSEARCH_SEARCH_MODE, *, __span__=None) -> list[RagChunk]:
    """Retrieve top-k chunks from a specific PDF using hybrid search."""
    rel_docpath = to_relative(docpath)

    client = _get_client()

    index_exists = client.indices.exists(index=OPENSEARCH_PDF_INDEX)
    if not index_exists:
        await index_pdf(docpath)
    elif needs_reindex(client, OPENSEARCH_PDF_INDEX):
        _delete_pdf_docs(client, rel_docpath)
        await index_pdf(docpath)
    else:
        count_resp = client.count(
            index=OPENSEARCH_PDF_INDEX,
            body={"query": {"term": {"docpath": rel_docpath}}},
        )
        if count_resp["count"] == 0:
            await index_pdf(docpath)

    ensure_pipeline(client)

    try:
        # embed_query is blocking HTTP I/O — keep it off the event loop
        query_emb: list[float] = await asyncio.to_thread(embed_query, query_text)
    except EmbeddingError as e:
        raise RAGRetrievalError(f"Failed to embed query: {e}") from e

    filters = [{"term": {"docpath": rel_docpath}}]
    if search_mode == "cosine":
        body = cosine_query(query_emb, topk, filters=filters)
        search_params: dict = {}
    else:
        body = hybrid_query(query_text, query_emb, topk, filters=filters)
        search_params = {"search_pipeline": PIPELINE_NAME}

    try:
        response = client.search(
            index=OPENSEARCH_PDF_INDEX,
            body=body,
            params=search_params,
        )
    except Exception as e:
        raise RAGRetrievalError(f"OpenSearch query failed: {e}") from e

    chunks: list[RagChunk] = []
    for hit in response["hits"]["hits"]:
        src = hit["_source"]
        chunks.append(RagChunk(
            chunk=src.get("text", ""),
            chunk_id=src.get("chunk_id"),
            score=round(float(hit.get("_score", 0.0)), 4),
            source_type=SourceType.pdf,
            source_path=src.get("source", rel_docpath),
            page_number=src.get("page_number"),
            section_heading=src.get("section_heading"),
            element_type=src.get("element_type"),
            is_image_table=src.get("is_image_table", False),
            metadata=src.get("metadata") or {},
            cleaned_text=src.get("cleaned_text"),
        ))

    set_retrieval_documents(
        __span__,
        chunks,
        content_fn=lambda c: c.chunk,
        score_fn=lambda c: c.score,
        id_fn=lambda c: docpath,
    )
    return chunks


@traced(
    "pdf_query_sector",
    kind="RETRIEVER",
    tracer="pdf-rag",
    input="query_text",
    arg_attrs={"retrieval.top_k": "topk", "pdf.sector_id": "sector_id"},
)
def query_sector(query_text: str, topk: int, sector_id: str, search_mode: str = OPENSEARCH_SEARCH_MODE, *, __span__=None) -> list[RagChunk]:
    """Retrieve top-k chunks from all PDFs belonging to a sector."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", sector_id):
        raise ValueError(f"Invalid sector_id: {sector_id!r}")
    client = _get_client()

    if not client.indices.exists(index=OPENSEARCH_PDF_INDEX):
        logger.warning("pdf_rag index does not exist — no sector documents indexed yet")
        return []

    ensure_pipeline(client)

    try:
        query_emb: list[float] = embed_query(query_text)
    except EmbeddingError as e:
        raise RAGRetrievalError(f"Failed to embed query: {e}") from e

    # Match all docs whose docpath starts with the sector folder
    prefix = f"data/sector_documents/{sector_id}/"
    filters = [{"prefix": {"docpath": prefix}}]

    if search_mode == "cosine":
        body = cosine_query(query_emb, topk, filters=filters)
        search_params: dict = {}
    else:
        body = hybrid_query(query_text, query_emb, topk, filters=filters)
        search_params = {"search_pipeline": PIPELINE_NAME}

    try:
        response = client.search(
            index=OPENSEARCH_PDF_INDEX,
            body=body,
            params=search_params,
        )
    except Exception as e:
        raise RAGRetrievalError(f"OpenSearch query failed: {e}") from e

    chunks: list[RagChunk] = []
    for hit in response["hits"]["hits"]:
        src = hit["_source"]
        chunks.append(RagChunk(
            chunk=src.get("text", ""),
            chunk_id=src.get("chunk_id"),
            score=round(float(hit.get("_score", 0.0)), 4),
            source_type=SourceType.pdf,
            source_path=src.get("source", ""),
            page_number=src.get("page_number"),
            section_heading=src.get("section_heading"),
            element_type=src.get("element_type"),
            is_image_table=src.get("is_image_table", False),
            metadata=src.get("metadata") or {},
            cleaned_text=src.get("cleaned_text"),
        ))

    if __span__:
        set_retrieval_documents(
            __span__,
            chunks,
            content_fn=lambda c: c.chunk,
            score_fn=lambda c: c.score,
            id_fn=lambda c: c.chunk_id or "",
        )
    logger.info("Sector query '%s' (sector=%s) returned %d chunks", query_text[:60], sector_id, len(chunks))
    return chunks


# ── Internal helpers ──────────────────────────────────────────────────────────


async def _enrich_image_table_docs(docs: list[dict]) -> None:
    """Replace broken markdown text with a vision LLM description for image table docs.

    Mutates docs in place. Skips silently on failure — broken markdown stays as fallback.
    Controlled by EMBED_IMAGE_TABLES in config.py.
    Vision LLM calls run in parallel via asyncio.create_task.
    """
    from config import EMBED_IMAGE_TABLES
    if not EMBED_IMAGE_TABLES:
        return
    from shared.llm_client import describe_table_image_async

    # Collect docs that need enrichment
    targets: list[tuple[int, str, str]] = []  # (index, image_path, heading)
    for i, doc in enumerate(docs):
        if not doc.get("is_image_table"):
            continue
        img_path = doc.get("metadata", {}).get("image_path", "")
        if not img_path:
            continue
        targets.append((i, str(to_absolute(img_path)), doc.get("section_heading", "")))

    if not targets:
        return

    logger.info("Enriching %d image table docs in parallel", len(targets))

    async def _describe(idx: int, path: str, heading: str) -> tuple[int, str]:
        return idx, await describe_table_image_async(path, heading)

    tasks = [asyncio.create_task(_describe(idx, path, heading)) for idx, path, heading in targets]
    for coro in asyncio.as_completed(tasks):
        idx, description = await coro
        if description:
            docs[idx]["text"] = description
            logger.info(
                "Vision-described table p.%s (%d chars)", docs[idx].get("page_number"), len(description)
            )


def _delete_pdf_docs(client, docpath: str) -> None:
    """Delete all indexed documents for a specific PDF."""
    try:
        client.delete_by_query(
            index=OPENSEARCH_PDF_INDEX,
            body={"query": {"term": {"docpath": docpath}}},
        )
        logger.info("Deleted existing documents for '%s'", docpath)
    except Exception as exc:
        logger.warning("Could not delete existing docs for '%s': %s", docpath, exc)


def _bulk_index(client, docs: list[dict], docpath: str) -> int:
    """Embed and bulk-index documents into the pdf_rag OpenSearch index."""
    import uuid
    from opensearchpy.helpers import bulk

    from shared.embedder import build_embed_text
    texts = [build_embed_text(d) for d in docs]

    try:
        embeddings = embed_documents(texts)
    except EmbeddingError as e:
        raise RAGRetrievalError(f"Document embedding failed: {e}") from e

    docpath_digest = hashlib.sha256(docpath.encode("utf-8")).hexdigest()[:16]
    actions = []
    for i, (doc, emb) in enumerate(zip(docs, embeddings)):
        # Deterministic per-docpath IDs — builtin hash() is randomized per process
        doc_id = f"pdf_{docpath_digest}_{i}"
        chunk_id = uuid.uuid4().hex[:12]
        actions.append({
            "_index": OPENSEARCH_PDF_INDEX,
            "_id": doc_id,
            "_source": {**doc, "embedding": emb, "chunk_id": chunk_id},
        })

    bulk(client, actions, chunk_size=500, request_timeout=120)
    logger.info("Indexed %d chunks for '%s'", len(actions), docpath)
    return len(actions)
