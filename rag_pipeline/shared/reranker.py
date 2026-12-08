"""
Cohere Rerank via OpenRouter for post-retrieval chunk reranking.

Calls the OpenRouter rerank endpoint once per invocation and exposes
`rerank_chunks()` which scores each RagChunk against the user query,
re-sorts by reranker score, and logs every position change.

Usage:
    from shared.reranker import rerank_chunks
    reranked = await rerank_chunks(query, chunks)
"""

from __future__ import annotations

from shared.logging_config import get_logger

import httpx

from config import OPENROUTER_API_KEY, RERANKER_MODEL

logger = get_logger("reranker")

_OPENROUTER_RERANK_URL = "https://openrouter.ai/api/v1/rerank"


# ── Scoring ──────────────────────────────────────────────────────────────────


async def _score_chunks(query: str, chunks: list) -> list[float]:
    """Call OpenRouter rerank API and return scores in original chunk order."""
    documents = [c.chunk for c in chunks]
    payload = {
        "model": RERANKER_MODEL,
        "query": query,
        "documents": documents,
        "top_n": len(documents),
    }
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(_OPENROUTER_RERANK_URL, headers=headers, json=payload)

    if not resp.is_success:
        raise httpx.HTTPStatusError(
            f"Rerank API {resp.status_code}: {resp.text}",
            request=resp.request,
            response=resp,
        )

    data = resp.json()
    results = data.get("results")
    if not results:
        logger.warning(
            "Reranker API returned no results (response keys: %s) — scores defaulting to 0.0",
            list(data.keys()),
        )
        return [0.0] * len(chunks)
    scores_by_index: dict[int, float] = {
        r["index"]: r["relevance_score"] for r in results
    }
    return [scores_by_index.get(i, 0.0) for i in range(len(chunks))]


# ── Position-change logging ──────────────────────────────────────────────────


def _compute_position_changes(
    chunks_before,
    chunks_after,
) -> tuple[list[str], int, bool]:
    old_order = {c.chunk_id if c.chunk_id else f"__no_id__:{c.chunk[:60]}": i for i, c in enumerate(chunks_before)}
    new_order = {c.chunk_id if c.chunk_id else f"__no_id__:{c.chunk[:60]}": i for i, c in enumerate(chunks_after)}

    moves: list[str] = []
    total_shift = 0

    for key, new_pos in new_order.items():
        old_pos = old_order.get(key)
        if old_pos is None:
            continue
        delta = old_pos - new_pos
        if delta != 0:
            label = key[:20]
            moves.append(f"  {label}…  #{old_pos+1} -> #{new_pos+1} ({'+' if delta > 0 else ''}{delta})")
            total_shift += abs(delta)

    top1_changed = False
    if chunks_before and chunks_after:
        old_top = chunks_before[0].chunk_id if chunks_before[0].chunk_id else chunks_before[0].chunk[:60]
        new_top = chunks_after[0].chunk_id if chunks_after[0].chunk_id else chunks_after[0].chunk[:60]
        top1_changed = old_top != new_top

    return moves, total_shift, top1_changed


def _log_position_changes(chunks_before, chunks_after) -> None:
    moves, total_shift, top1_changed = _compute_position_changes(chunks_before, chunks_after)
    n_changed = len(moves)
    n_total = len(chunks_after)

    if n_changed == 0:
        logger.info("Reranker: no position changes (%d chunks)", n_total)
        return

    logger.info(
        "Reranker: %d/%d chunks changed position, total shift=%d%s",
        n_changed,
        n_total,
        total_shift,
        " | TOP-1 CHANGED" if top1_changed else "",
    )



# ── Debug persistence ────────────────────────────────────────────────────────


def _dump_debug_file(
    query: str,
    chunks_before: list,
    chunks_after: list,
    scores: list[float],
    run_dir=None,
) -> None:
    if run_dir is None:
        logger.debug("No run_dir set — skipping reranker debug dump")
        return

    score_map = {
        (c.chunk_id or c.chunk[:40]): s
        for c, s in zip(chunks_before, scores)
    }

    lines: list[str] = []
    lines.append(f"Query: {query}\n")
    lines.append("=" * 80)
    lines.append("BEFORE reranking (retrieval order)")
    lines.append("=" * 80)
    for i, c in enumerate(chunks_before):
        cid = c.chunk_id or "no-id"
        lines.append(
            f"\n#{i+1:>3}  score={c.score:.4f}  chunk_id={cid}  "
            f"src={c.source_type.value}\n{c.chunk}\n"
        )

    lines.append("")
    lines.append("=" * 80)
    lines.append("POSITION CHANGES")
    lines.append("=" * 80)
    moves, total_shift, top1_changed = _compute_position_changes(chunks_before, chunks_after)
    if moves:
        lines.append(
            f"Summary: {len(moves)}/{len(chunks_after)} chunks changed position, "
            f"total shift={total_shift}{' | TOP-1 CHANGED' if top1_changed else ''}"
        )
        for line in moves:
            lines.append(line)
    else:
        lines.append("No position changes.")

    lines.append("")
    lines.append("=" * 80)
    lines.append("AFTER reranking (reranker order)")
    lines.append("=" * 80)
    for i, c in enumerate(chunks_after):
        cid = c.chunk_id or "no-id"
        rr_score = score_map.get(c.chunk_id or c.chunk[:40], 0.0)
        lines.append(
            f"\n#{i+1:>3}  reranker={rr_score:.4f}  retrieval={c.score:.4f}  "
            f"chunk_id={cid}  src={c.source_type.value}\n{c.chunk}\n"
        )

    filepath = run_dir / "reranker_debug.txt"
    filepath.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Reranker debug written to %s", filepath)


# ── Public API ───────────────────────────────────────────────────────────────


async def rerank_chunks(query: str, chunks: list, run_dir=None) -> list:
    """
    Rerank RagChunks using Cohere Rerank via OpenRouter.

    Returns a new list sorted by reranker score (descending).
    Each chunk gets metadata["reranker_score"] attached.
    """
    if not chunks:
        return chunks

    logger.info("Reranking %d chunks via %s (query: %s…)", len(chunks), RERANKER_MODEL, query[:80])
    try:
        scores = await _score_chunks(query, chunks)
    except Exception:
        logger.error(
            "Reranker failed — returning chunks in original order",
            exc_info=True,
        )
        return chunks

    original_order = list(chunks)
    for chunk, score in zip(chunks, scores):
        chunk.metadata["reranker_score"] = round(score, 6)

    reranked = sorted(chunks, key=lambda c: c.metadata["reranker_score"], reverse=True)

    _log_position_changes(original_order, reranked)
    _dump_debug_file(query, original_order, reranked, scores, run_dir=run_dir)

    return reranked
