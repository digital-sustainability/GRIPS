"""
OpenSearch client, index lifecycle, and hybrid search pipeline utilities.

Replaces shared/chroma_utils.py for the OpenSearch backend.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from opensearchpy import OpenSearch

from shared.logging_config import get_logger
from shared.exceptions import RAGRetrievalError

logger = get_logger("opensearch-utils")

# Shared pipeline name used by the pdf_rag index
PIPELINE_NAME = "rag_hybrid_pipeline"


def get_client() -> OpenSearch:
    """Return an OpenSearch client (no SSL, internal network)."""
    from opensearchpy import OpenSearch
    from config import OPENSEARCH_HOST, OPENSEARCH_PORT, OPENSEARCH_USER, OPENSEARCH_PASSWORD

    auth = (OPENSEARCH_USER, OPENSEARCH_PASSWORD) if OPENSEARCH_USER else None
    return OpenSearch(
        hosts=[{"host": OPENSEARCH_HOST, "port": OPENSEARCH_PORT}],
        http_auth=auth,
        use_ssl=False,
        verify_certs=False,
        ssl_show_warn=False,
        timeout=30,
        max_retries=3,
        retry_on_timeout=True,
    )


def wait_for_ready(client, max_retries: int = 20, delay: float = 3.0) -> None:
    """Block until OpenSearch responds to a basic ping."""
    for attempt in range(1, max_retries + 1):
        try:
            if client.ping():
                logger.info("OpenSearch is reachable")
                return
        except Exception as exc:
            logger.info("OpenSearch not ready yet (attempt %d/%d): %s", attempt, max_retries, exc)
        time.sleep(delay)
    raise RAGRetrievalError(f"OpenSearch not reachable after {max_retries} attempts")


def embedding_stamp() -> dict[str, str | int]:
    """Return current embedding config as a metadata dict (stored in index _meta)."""
    from config import EMBEDDING_MODEL, EMBEDDING_DIMENSIONS
    return {
        "embedding_model": EMBEDDING_MODEL,
        "embedding_provider": "openrouter",
        "embedding_dimensions": EMBEDDING_DIMENSIONS,
    }


def needs_reindex(client, index_name: str) -> bool:
    """Return True if the stored embedding config differs from the current config."""
    from config import EMBEDDING_MODEL, EMBEDDING_DIMENSIONS

    try:
        mapping = client.indices.get_mapping(index=index_name)
        meta = mapping[index_name]["mappings"].get("_meta", {})
        if (
            meta.get("embedding_model") != EMBEDDING_MODEL
            or meta.get("embedding_provider") != "openrouter"
            or meta.get("embedding_dimensions") != EMBEDDING_DIMENSIONS
        ):
            logger.warning(
                "Embedding config mismatch on '%s': stored=%s/%s/%s current=openrouter/%s/%s — re-indexing.",
                index_name,
                meta.get("embedding_provider"),
                meta.get("embedding_model"),
                meta.get("embedding_dimensions"),
                EMBEDDING_MODEL,
                EMBEDDING_DIMENSIONS,
            )
            return True
    except Exception:
        logger.debug("Could not check embedding stamp on index — assuming no reindex needed", exc_info=True)
    return False


def _build_mappings(extra_fields: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return index mappings with knn_vector + BM25 text fields + metadata fields."""
    from config import EMBEDDING_DIMENSIONS

    fields: dict[str, Any] = {
        "embedding": {
            "type": "knn_vector",
            "dimension": EMBEDDING_DIMENSIONS,
            "method": {
                "name": "hnsw",
                "space_type": "cosinesimil",
                "engine": "lucene",
            },
        },
        "text": {"type": "text", "analyzer": "standard"},
        "source": {"type": "keyword"},
        "chunk_id": {"type": "keyword"},
        "chunk_idx": {"type": "integer"},
        "page_number": {"type": "integer"},
        "section_heading": {"type": "text"},
        "element_type": {"type": "keyword"},
        "is_image_table": {"type": "boolean"},
        "metadata": {"type": "object", "dynamic": True},
    }
    if extra_fields:
        fields.update(extra_fields)

    return {
        "_meta": embedding_stamp(),
        "properties": fields,
    }


def ensure_index(client, index_name: str, extra_fields: dict[str, Any] | None = None) -> None:
    """Create the index if it does not exist."""
    if client.indices.exists(index=index_name):
        return
    body = {
        "settings": {
            "index": {
                "knn": True,
                "knn.algo_param.ef_search": 100,
                "number_of_shards": 1,
                "number_of_replicas": 0,
            }
        },
        "mappings": _build_mappings(extra_fields),
    }
    client.indices.create(index=index_name, body=body)
    logger.info("Created OpenSearch index '%s'", index_name)


def delete_index(client, index_name: str) -> None:
    """Delete an index if it exists."""
    if client.indices.exists(index=index_name):
        client.indices.delete(index=index_name)
        logger.info("Deleted OpenSearch index '%s'", index_name)


def ensure_pipeline(client) -> None:
    """Create or update the hybrid search pipeline (RRF if available, else min_max + arithmetic_mean).

    Always attempts RRF first on each call so the pipeline upgrades automatically
    once a newer neural-search version supports it.
    """
    # Try RRF (OpenSearch 2.12+ with neural-search plugin supporting score-ranker-processor)
    rrf_body = {
        "description": "Hybrid search with Reciprocal Rank Fusion",
        "phase_results_processors": [
            {
                "score-ranker-processor": {
                    "combination": {"technique": "rrf"}
                }
            }
        ],
    }
    fallback_body = {
        "description": "Hybrid search with min-max normalization",
        "phase_results_processors": [
            {
                "normalization-processor": {
                    "normalization": {"technique": "min_max"},
                    "combination": {
                        "technique": "arithmetic_mean",
                        "parameters": {"weights": [0.4, 0.6]},  # BM25 : kNN
                    },
                }
            }
        ],
    }

    for body, label in [(rrf_body, "RRF"), (fallback_body, "min_max+arithmetic_mean")]:
        try:
            client.transport.perform_request(
                "PUT", f"/_search/pipeline/{PIPELINE_NAME}", body=body
            )
            logger.info("Hybrid search pipeline '%s' set to %s", PIPELINE_NAME, label)
            return
        except Exception as exc:
            logger.warning("Pipeline '%s' with %s not available: %s — trying next option", PIPELINE_NAME, label, exc)

    logger.error("Could not create search pipeline — hybrid search may not work correctly")


def hybrid_query(
    query_text: str,
    query_emb: list[float],
    topk: int,
    filters: list[dict] | None = None,
) -> dict:
    """Build a hybrid kNN + BM25 query body with optional term filters."""
    match_q: dict = {"match": {"text": {"query": query_text}}}
    knn_q: dict = {"knn": {"embedding": {"vector": query_emb, "k": topk * 2}}}

    if filters:
        filter_clause = filters[0] if len(filters) == 1 else {"bool": {"must": filters}}
        sub_queries = [
            {"bool": {"must": match_q, "filter": filter_clause}},
            {"bool": {"must": knn_q, "filter": filter_clause}},
        ]
    else:
        sub_queries = [match_q, knn_q]

    return {
        "query": {"hybrid": {"queries": sub_queries}},
        "size": topk,
    }


def cosine_query(
    query_emb: list[float],
    topk: int,
    filters: list[dict] | None = None,
) -> dict:
    """Build a pure kNN (cosine similarity) query body with optional term filters."""
    knn_clause: dict = {"vector": query_emb, "k": topk}
    if filters:
        knn_clause["filter"] = (
            filters[0] if len(filters) == 1 else {"bool": {"must": filters}}
        )
    return {
        "query": {"knn": {"embedding": knn_clause}},
        "size": topk,
    }
