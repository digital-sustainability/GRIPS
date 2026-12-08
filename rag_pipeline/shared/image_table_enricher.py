"""
Post-indexing enrichment for image table chunks.

Scans an OpenSearch index for chunks where is_image_table=True, calls the
vision LLM to produce a plain-text description, re-embeds with the heading
prefix, and updates the document in place via the OpenSearch _update API.

Used by the POST /enrich-image-tables endpoint in main.py.
"""

from __future__ import annotations

from shared.logging_config import get_logger

logger = get_logger("image-table-enricher")


def enrich_index(
    client,
    index_name: str,
    docpath_filter: str | None,
    dry_run: bool,
    results: dict,
) -> None:
    """Scan one OpenSearch index for image table docs and enrich them.

    Mutates *results* in place:
        results["updated"]  — docs successfully described and updated
        results["skipped"]  — docs with no image_path or dry_run hits
        results["failed"]   — docs where vision description returned empty
        results["details"]  — per-doc status list
    """
    from shared.llm_client import describe_table_image
    from shared.embedder import embed_documents, build_embed_text

    if not client.indices.exists(index=index_name):
        logger.info("Index '%s' does not exist — skipping", index_name)
        return

    query: dict = {"term": {"is_image_table": True}}
    if docpath_filter and index_name == "pdf_rag":
        query = {"bool": {"must": [query, {"term": {"docpath": docpath_filter}}]}}

    resp = client.search(index=index_name, body={"query": query, "size": 500})

    for hit in resp["hits"]["hits"]:
        doc_id: str = hit["_id"]
        src: dict = hit["_source"]
        img_path: str = (src.get("metadata") or {}).get("image_path", "")
        page = src.get("page_number")
        heading: str = src.get("section_heading", "")

        detail: dict = {
            "index": index_name,
            "doc_id": doc_id,
            "page_number": page,
            "section_heading": heading,
            "status": None,
        }

        if not img_path:
            detail["status"] = "skipped_no_image_path"
            results["skipped"] += 1
            results["details"].append(detail)
            continue

        from shared.path_utils import to_absolute
        description = describe_table_image(str(to_absolute(img_path)), heading)
        if not description:
            detail["status"] = "failed_no_description"
            results["failed"] += 1
            results["details"].append(detail)
            continue

        if dry_run:
            detail["status"] = "dry_run"
            detail["preview"] = description
            results["skipped"] += 1
            detail["image_path"] = src.get("metadata", {}).get("image_path")
            detail["old_text"] = src.get("text")
            results["details"].append(detail)
            continue

        # Re-embed with the new description (heading prefix applied via build_embed_text)
        embed_doc = {**src, "text": description}
        embeddings = embed_documents([build_embed_text(embed_doc)])
        if not embeddings:
            detail["status"] = "failed_no_embedding"
            results["failed"] += 1
            results["details"].append(detail)
            continue
        new_emb = embeddings[0]

        try:
            client.update(
                index=index_name,
                id=doc_id,
                body={"doc": {"text": description, "embedding": new_emb}},
            )
        except Exception:
            logger.warning("Failed to update doc %s in '%s'", doc_id, index_name, exc_info=True)
            detail["status"] = "failed_update"
            results["failed"] += 1
            results["details"].append(detail)
            continue
        logger.info("Updated image table doc %s (p.%s) in '%s'", doc_id, page, index_name)
        detail["status"] = "updated"
        results["updated"] += 1
        results["details"].append(detail)
