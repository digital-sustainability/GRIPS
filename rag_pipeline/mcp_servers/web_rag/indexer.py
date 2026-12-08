"""
Web search result indexer — stores Tavily results in OpenSearch for chunk_id-based resolution.

Separate from pdf_rag. No vector embeddings — pure key-value store.
Deletion is non-permanent and keyed by analysis_id, mirroring the docpath isolation pattern
used for user-uploaded PDFs.

chunk_id is deterministic: SHA-256(url + content[:64])[:12]
Same url+content always produces the same chunk_id, so re-running a search
produces stable identifiers.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).parents[3]))

from shared.logging_config import get_logger

logger = get_logger("web-rag")

_WEB_INDEX_MAPPINGS = {
    "mappings": {
        "properties": {
            "chunk_id":    {"type": "keyword"},
            "url":         {"type": "keyword"},
            "title":       {"type": "text"},
            "content":     {"type": "text"},
            "score":       {"type": "float"},
            "analysis_id": {"type": "keyword"},
            "query":       {"type": "text"},
            "indexed_at":  {"type": "date"},
        }
    }
}


def _chunk_id(url: str, content: str) -> str:
    """Stable deterministic chunk_id: SHA-256(url + content[:64])[:12]."""
    return hashlib.sha256((url + content[:64]).encode()).hexdigest()[:12]


def _ensure_web_index(client) -> None:
    from config import OPENSEARCH_WEB_INDEX
    if not client.indices.exists(index=OPENSEARCH_WEB_INDEX):
        client.indices.create(index=OPENSEARCH_WEB_INDEX, body=_WEB_INDEX_MAPPINGS)
        logger.info("Created OpenSearch index '%s'", OPENSEARCH_WEB_INDEX)


def index_web_results(results: list, analysis_id: int, query: str) -> list[str]:
    """Upsert raw web search results into web_rag. Returns chunk_ids in same order as input.

    Each result's chunk_id is set in-place on the result object before returning.
    """
    from config import OPENSEARCH_WEB_INDEX
    from shared.opensearch_utils import get_client

    client = get_client()
    _ensure_web_index(client)

    now = datetime.now(timezone.utc).isoformat()
    chunk_ids: list[str] = []

    for r in results:
        cid = _chunk_id(r.url, r.content)
        r.chunk_id = cid
        chunk_ids.append(cid)
        client.index(
            index=OPENSEARCH_WEB_INDEX,
            id=cid,  # chunk_id as document id → natural upsert behaviour
            body={
                "chunk_id":    cid,
                "url":         r.url,
                "title":       r.title,
                "content":     r.content,
                "score":       r.score,
                "analysis_id": str(analysis_id),
                "query":       query,
                "indexed_at":  now,
            },
        )

    logger.info("Indexed %d web results for analysis_id=%s", len(results), analysis_id)
    return chunk_ids


def index_synthesis_result(answer: str, sources: list[dict], analysis_id: int, query: str) -> str:
    """Index a synthesis answer as a single web chunk. Returns its chunk_id.

    The primary url is taken from the first source (best available). The stored
    content is the synthesis answer text — used by the verifier to resolve the url.
    """
    from config import OPENSEARCH_WEB_INDEX
    from shared.opensearch_utils import get_client

    primary_url = sources[0].get("url", "") if sources else ""
    cid = _chunk_id(primary_url + "synthesis", answer)

    client = get_client()
    _ensure_web_index(client)

    client.index(
        index=OPENSEARCH_WEB_INDEX,
        id=cid,
        body={
            "chunk_id":    cid,
            "url":         primary_url,
            "title":       "Synthesized answer",
            "content":     answer,
            "score":       1.0,
            "analysis_id": str(analysis_id),
            "query":       query,
            "indexed_at":  datetime.now(timezone.utc).isoformat(),
        },
    )

    logger.info("Indexed synthesis result (chunk_id=%s) for analysis_id=%s", cid, analysis_id)
    return cid


def get_web_chunk(chunk_id: str) -> dict | None:
    """Look up a web chunk by chunk_id. Returns the _source dict or None if not found."""
    from config import OPENSEARCH_WEB_INDEX
    from shared.opensearch_utils import get_client

    client = get_client()
    try:
        result = client.get(index=OPENSEARCH_WEB_INDEX, id=chunk_id)
        return result["_source"]
    except Exception:
        logger.warning("Failed to retrieve web chunk %s", chunk_id, exc_info=True)
        return None


def delete_web_chunks(analysis_id: int) -> int:
    """Delete all web chunks associated with an analysis_id. Returns count deleted."""
    from config import OPENSEARCH_WEB_INDEX
    from shared.opensearch_utils import get_client

    client = get_client()
    try:
        result = client.delete_by_query(
            index=OPENSEARCH_WEB_INDEX,
            body={"query": {"term": {"analysis_id": str(analysis_id)}}},
        )
        deleted = result.get("deleted", 0)
        logger.info("Deleted %d web chunks for analysis_id=%s", deleted, analysis_id)
        return deleted
    except Exception as exc:
        logger.warning("Could not delete web chunks for analysis_id=%s: %s", analysis_id, exc)
        return 0
