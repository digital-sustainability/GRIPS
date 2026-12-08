"""
Intelligence Gate — decides if retrieved chunks are sufficient to answer the query.

Strategy (hybrid):
  1. If avg cosine >= GAP_THRESHOLD  →  sufficient (no LLM call)
  2. If no chunks at all             →  insufficient (no LLM call)
  3. Borderline (below threshold but chunks exist)  →  ask Claude for a binary decision
     This prevents the threshold from being too rigid for edge cases.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from config import GAP_THRESHOLD, HYBRID_GAP_THRESHOLD, COORDINATOR_MODEL, OPENSEARCH_SEARCH_MODE
from shared.schemas import MergedRagResult, GapAnalysis
from shared.llm_client import complete
from shared.logging_config import get_logger
from shared.run_config import resolve
from shared.sse_context import emit_sse
from shared.exceptions import LLMParsingError
from shared.nlp_utils import parse_llm_json

logger = get_logger("gap-analyzer")


def analyze_gap(merged: MergedRagResult, original_prompt: str) -> GapAnalysis:
    """
    Determine if retrieved chunks are sufficient to answer the query.

    Uses hybrid strategy:
    1. If avg similarity >= threshold → sufficient
    2. If no chunks → insufficient
    3. Borderline → ask Claude for binary decision

    Args:
        merged: Merged RAG results with similarity scores
        original_prompt: User's original query

    Returns:
        GapAnalysis with sufficiency decision and reasoning
    """
    # Fast path 1 — no chunks
    if not merged.chunks:
        return GapAnalysis(
            sufficient=False,
            avg_similarity=0.0,
            reason="No chunks retrieved from any source",
        )

    # Fast path 2 — above threshold (threshold depends on search mode)
    search_mode = resolve("search_mode", OPENSEARCH_SEARCH_MODE)
    default_threshold = HYBRID_GAP_THRESHOLD if search_mode == "hybrid" else GAP_THRESHOLD
    gap_threshold = resolve("gap_threshold", default_threshold)
    if merged.avg_similarity >= gap_threshold:
        return GapAnalysis(
            sufficient=True,
            avg_similarity=merged.avg_similarity,
            reason=f"avg similarity {merged.avg_similarity:.3f} ≥ threshold {gap_threshold}",
        )

    # Borderline — ask LLM
    emit_sse(
        "progress",
        f"Borderline similarity ({merged.avg_similarity:.3f}) — asking LLM to assess knowledge gap…",
        step="gap_analysis",
    )
    context = "\n---\n".join(c.chunk for c in merged.chunks) + "\n"
    user_msg = (
        f"Ursprüngliche Anfrage: {original_prompt}\n\n"
        f"Abgerufener Kontext (durchschn. Ähnlichkeit {merged.avg_similarity:.3f}):\n{context}\n\n"
        "Enthält dieser Kontext ausreichende Informationen, um die Anfrage direkt zu beantworten? "
        'Antworte nur mit JSON: {"sufficient": true|false, "reason": "Begründung in einem Satz"}'
    )

    try:
        text = complete(
            resolve("coordinator_model", COORDINATOR_MODEL),
            messages=[{"role": "user", "content": user_msg}],
            max_tokens=1500,
        )
        result = parse_llm_json(text, caller="gap_analyzer")
        return GapAnalysis(
            sufficient=bool(result["sufficient"]),
            avg_similarity=merged.avg_similarity,
            reason=result.get("reason", "LLM decision"),
        )
    except LLMParsingError as e:
        logger.warning(
            "Gap analysis LLM response parse failed: %s. "
            "Defaulting to web search. Response: %s",
            e,
            text[:200],
        )
        return GapAnalysis(
            sufficient=False,
            avg_similarity=merged.avg_similarity,
            reason="Gap analysis parse error — triggering web search",
        )
    except KeyError as e:
        logger.warning(
            "Gap analysis LLM response missing required field: %s. "
            "Defaulting to web search.",
            str(e),
        )
        return GapAnalysis(
            sufficient=False,
            avg_similarity=merged.avg_similarity,
            reason="Gap analysis schema error — triggering web search",
        )
    except Exception as e:
        logger.error(
            "Gap analysis failed with unexpected error: %s: %s. "
            "Defaulting to web search.",
            type(e).__name__,
            str(e),
            exc_info=True,
        )
        return GapAnalysis(
            sufficient=False,
            avg_similarity=merged.avg_similarity,
            reason="Gap analysis error — triggering web search",
        )
