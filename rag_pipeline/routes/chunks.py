"""
Chunk metadata and file-serving routes.

GET /chunks/{chunk_id}        → chunk metadata (bbox, page, source, …)
GET /chunks/{chunk_id}/pdf    → stream the source PDF for a chunk
GET /chunks/{chunk_id}/image  → serve the table screenshot PNG for an image-table chunk
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from config import OPENSEARCH_PDF_INDEX, OPENSEARCH_WEB_INDEX, PROJECT_ROOT
from shared.path_utils import to_absolute
from shared.opensearch_utils import get_client
from shared.logging_config import get_logger

router = APIRouter(tags=["chunks"])

logger = get_logger("routes.chunks")

_CHUNK_QUERY_FIELDS = {"excludes": ["embedding"]}


def _resolve_served_path(stored_path: str) -> Path:
    """Resolve a path stored in OpenSearch and refuse anything outside the project root."""
    path = to_absolute(stored_path).resolve()
    try:
        path.relative_to(PROJECT_ROOT.resolve())
    except ValueError:
        logger.error("Refusing to serve file outside project root: %s", stored_path)
        raise HTTPException(status_code=403, detail="File path outside allowed directory")
    return path


def _find_chunk(client, chunk_id: str, source_fields: dict | None = None):
    """Search all indices for a chunk by chunk_id. Returns (hits, index_name) or ([], None)."""
    query = {"query": {"term": {"chunk_id": chunk_id}}, "size": 1}
    if source_fields:
        query["_source"] = source_fields

    for index_name in [OPENSEARCH_PDF_INDEX, OPENSEARCH_WEB_INDEX]:
        try:
            resp = client.search(index=index_name, body=query)
            hits = resp.get("hits", {}).get("hits", [])
            if hits:
                return hits, index_name
        except Exception:
            logger.warning("OpenSearch search failed for index %s, chunk %s", index_name, chunk_id, exc_info=True)
            continue

    return [], None


@router.get("/chunks/{chunk_id}")
async def get_chunk_metadata(chunk_id: str) -> dict:
    """Return stored metadata for a chunk by chunk_id.

    Searches pdf_rag and web_rag.
    Web chunks return url + content; pdf chunks return source path + text fields.
    """
    client = get_client()
    query = {
        "query": {"term": {"chunk_id": chunk_id}},
        "size": 1,
        "_source": {"excludes": ["embedding"]},
    }

    for index_name in [OPENSEARCH_PDF_INDEX, OPENSEARCH_WEB_INDEX]:
        try:
            resp = client.search(index=index_name, body=query)
            hits = resp.get("hits", {}).get("hits", [])
            if not hits:
                continue
            src = hits[0]["_source"]

            if index_name == OPENSEARCH_WEB_INDEX:

                return {
                    "chunk_id": chunk_id,
                    "source_type": "web",
                    "url": src.get("url"),
                    "title": src.get("title"),
                    "content": src.get("content", ""),
                    "score": src.get("score"),
                    "analysis_id": src.get("analysis_id"),
                    "query": src.get("query"),
                    "indexed_at": src.get("indexed_at"),
                }

            return {
                "chunk_id": chunk_id,
                "source_type": "pdf",
                "source": src.get("source"),
                "page_number": src.get("page_number"),
                "section_heading": src.get("section_heading"),
                "element_type": src.get("element_type"),
                "is_image_table": src.get("is_image_table", False),
                "metadata": src.get("metadata") or {},
                "text": src.get("text", ""),
                "cleaned_text": src.get("cleaned_text", ""),
            }
        except Exception:
            logger.warning("OpenSearch search failed for index %s, chunk %s", index_name, chunk_id, exc_info=True)
            continue

    raise HTTPException(status_code=404, detail=f"Chunk '{chunk_id}' not found")


@router.get("/chunks/{chunk_id}/pdf")
async def serve_chunk_pdf(chunk_id: str):
    """Stream the source PDF for a given chunk_id."""
    client = get_client()
    query = {"query": {"term": {"chunk_id": chunk_id}}, "size": 1, "_source": ["source"]}

    source_path = None
    try:
        resp = client.search(index=OPENSEARCH_PDF_INDEX, body=query)
        hits = resp.get("hits", {}).get("hits", [])
        if hits:
            source_path = hits[0]["_source"].get("source")
    except Exception:
        logger.warning("OpenSearch lookup failed for PDF chunk %s", chunk_id, exc_info=True)

    if not source_path:
        raise HTTPException(status_code=404, detail=f"Chunk '{chunk_id}' not found")

    path = _resolve_served_path(source_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"PDF not found on disk: {source_path}")

    return FileResponse(path=str(path), media_type="application/pdf", filename=path.name)


@router.get("/chunks/{chunk_id}/image")
async def serve_chunk_image(chunk_id: str):
    """Serve the table screenshot PNG for a complex image-table chunk."""
    client = get_client()
    query = {"query": {"term": {"chunk_id": chunk_id}}, "size": 1, "_source": ["metadata"]}

    image_path = None
    try:
        resp = client.search(index=OPENSEARCH_PDF_INDEX, body=query)
        hits = resp.get("hits", {}).get("hits", [])
        if hits:
            image_path = (hits[0]["_source"].get("metadata") or {}).get("image_path")
    except Exception:
        logger.warning("OpenSearch lookup failed for image chunk %s", chunk_id, exc_info=True)

    if not image_path:
        raise HTTPException(status_code=404, detail=f"No image for chunk '{chunk_id}'")

    path = _resolve_served_path(image_path)
    if not path.exists():
        logger.error("Image not found. Stored: %s | resolved: %s", image_path, path)
        raise HTTPException(status_code=404, detail=f"Image not found on disk: {image_path}")

    return FileResponse(path=str(path), media_type="image/png", filename=path.name)
