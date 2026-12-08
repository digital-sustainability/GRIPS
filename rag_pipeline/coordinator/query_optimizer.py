"""
Web Search Optimizer — generates targeted search queries for retry rounds.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from config import COORDINATOR_MODEL, QUERY_MAX_CHARS, QUERY_OPTIMIZER_MAX_ATTEMPTS
from shared.llm_client import complete
from shared.schemas import FailedSource
from shared.logging_config import get_logger
from shared.run_config import resolve
from shared.sse_context import emit_sse

logger = get_logger("query_optimizer")

WEB_SEARCH_STEP = "web_search"


def _build_failure_context(failed_sources: list[FailedSource]) -> str:
    if not failed_sources:
        return "Kein vorheriger Suchversuch."
    lines = [f"- URL: {f.url or 'N/A'} | Grund: {f.reason}" for f in failed_sources]
    return "Zuvor fehlgeschlagene Quellen:\n" + "\n".join(lines)


def _build_user_message(
    *,
    original_prompt: str,
    retry_count: int,
    failure_context: str,
    query_max_chars: int,
) -> str:
    return (
        f"Ursprüngliche Benutzeranfrage: {original_prompt}\n\n"
        f"Wiederholungsversuch #{retry_count}\n"
        f"{failure_context}\n\n"
        "Generiere EINE präzise, spezifische Websuchanfrage, die bessere "
        "Beschaffungsquellen als der vorherige Versuch findet. "
        "Fokussiere auf regulatorische Datenbanken, offizielle EU-Publikationen oder "
        "anerkannte Normungsgremien. "
        f"Die Anfrage darf maximal {query_max_chars} Zeichen lang sein. "
        "Gib nur den Suchstring zurück — keine Erklärung."
    )


def _normalize_query(text: str) -> str:
    return text.strip().strip('"')


def _truncate_query(text: str, max_chars: int) -> str:
    return text[:max_chars].rstrip()


def optimize_query(
    original_prompt: str,
    failed_sources: list[FailedSource],
    retry_count: int,
) -> str:
    """
    Generate a refined web search query with length constraints.

    Returns:
        A single optimised search query string (≤ QUERY_MAX_CHARS characters)
    """
    query_max_chars = resolve("query_max_chars", QUERY_MAX_CHARS)
    failure_context = _build_failure_context(failed_sources)
    shortest_query: str | None = None

    for length_attempt in range(1, QUERY_OPTIMIZER_MAX_ATTEMPTS + 1):
        user_msg = _build_user_message(
            original_prompt=original_prompt,
            retry_count=retry_count,
            failure_context=failure_context,
            query_max_chars=query_max_chars,
        )

        try:
            emit_sse(
                "progress",
                f"Generating optimized search query (attempt {length_attempt}/{QUERY_OPTIMIZER_MAX_ATTEMPTS})…",
                step=WEB_SEARCH_STEP,
            )

            query = _normalize_query(
                complete(
                    resolve("coordinator_model", COORDINATOR_MODEL),
                    messages=[{"role": "user", "content": user_msg}],
                )
            )

            if shortest_query is None or len(query) < len(shortest_query):
                shortest_query = query

            if len(query) <= query_max_chars:
                emit_sse("progress", "Search query ready", step=WEB_SEARCH_STEP)
                return query

        except Exception as exc:
            logger.error(
                "Query optimization attempt %d failed: %s",
                length_attempt,
                exc,
            )

    if shortest_query:
        logger.warning(
            "Query optimization: all %d attempts exhausted, using shortest (%d chars): %s",
            QUERY_OPTIMIZER_MAX_ATTEMPTS,
            len(shortest_query),
            shortest_query,
        )
        emit_sse(
            "progress",
            f"Query exceeded length limit — truncated to {query_max_chars} chars",
            step=WEB_SEARCH_STEP,
        )
        return _truncate_query(shortest_query, query_max_chars)

    logger.error("Query optimization failed completely — falling back to original prompt")
    emit_sse(
        "progress",
        "Query optimization failed — using original prompt as search query",
        step=WEB_SEARCH_STEP,
    )
    return _truncate_query(original_prompt, query_max_chars)
