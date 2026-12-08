"""
Web search with Claude synthesis — Mode M.

Calls Tavily for sources, then uses Claude to produce a grounded answer.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[3]))

from shared.schemas import WebSearchSynthesisResponse
from shared.llm_client import complete_async
from shared.logging_config import get_logger
from shared.tracing import traced, set_retrieval_documents
from shared.exceptions import LLMParsingError
from shared.nlp_utils import parse_llm_json
from mcp_servers.websearch.raw_search import _tavily_search, _format_sources

logger = get_logger("websearch")

_DEFAULT_SYSTEM = (
    "Du bist ein Beschaffungsforschungsassistent. "
    "Beantworte die Frage des Benutzers NUR anhand der bereitgestellten Websuchergebnisse. "
    "Zitiere Quellen mit ihrer [Nummer]. "
    "Falls die Ergebnisse keine ausreichenden Informationen enthalten, weise explizit darauf hin. "
    "Gib nur gültiges JSON zurück: "
    '{"answer": "...", "sources": [{"title": "...", "url": "..."}]}'
)


def _build_fallback(
    results: list[dict], tavily_answer: str, fallback_msg: str = "No synthesis available.",
) -> WebSearchSynthesisResponse:
    """Build a fallback response from raw Tavily results when synthesis fails."""
    sources: list[dict[str, str]] = [
        {"title": r.get("title", ""), "url": r.get("url", "")} for r in results
    ]
    return WebSearchSynthesisResponse(
        answer=tavily_answer or fallback_msg,
        sources=sources,
    )


@traced(
    "tavily_search",
    kind="RETRIEVER",
    tracer="websearch",
    input="query",
    output=lambda r: f"{len(r[1])} results",
    arg_attrs={"tavily.max_results": "max_results", "tavily.search_depth": "search_depth"},
)
async def _traced_tavily(
    query: str,
    max_results: int,
    search_depth: str,
    include_domains: list[str] | None,
    exclude_domains: list[str] | None,
    *,
    __span__=None,
) -> tuple[dict, list[dict], str]:
    """Tavily search with tracing — returns (raw_data, results, tavily_answer)."""
    data: dict = await _tavily_search(
        query=query,
        max_results=max_results,
        search_depth=search_depth,
        include_domains=include_domains,
        exclude_domains=exclude_domains,
    )
    results: list[dict] = data.get("results", [])
    tavily_answer: str = data.get("answer", "")

    __span__.set_attribute("tavily.result_count", len(results))
    set_retrieval_documents(
        __span__,
        results[:20],
        content_fn=lambda r: r.get("title", ""),
        score_fn=lambda r: r.get("score", 0.0),
        id_fn=lambda r: r.get("url", ""),
    )

    return data, results, tavily_answer


@traced(
    "websearch_synthesis",
    kind="CHAIN",
    tracer="websearch",
    input="query",
    output=lambda r: r.answer[:2000],
)
async def search_and_synthesise(
    query: str,
    max_results: int = 5,
    search_depth: str = "advanced",
    system_prompt: str = "",
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
    *,
    __span__=None,
) -> WebSearchSynthesisResponse:
    """Search the web with Tavily and synthesize results with Claude."""
    from config import COORDINATOR_MODEL

    # Step 1 — Tavily search (child span via @traced)
    _, results, tavily_answer = await _traced_tavily(
        query=query,
        max_results=max_results,
        search_depth=search_depth,
        include_domains=include_domains,
        exclude_domains=exclude_domains,
    )

    if not results:
        return WebSearchSynthesisResponse(answer="No web results found.", sources=[])

    # Step 2 — Claude synthesis (llm_client creates its own child span)
    sources_text: str = _format_sources(results)
    system: str = system_prompt or _DEFAULT_SYSTEM
    user_msg: str = f"Question: {query}\n\nWeb search results:\n{sources_text}"
    if tavily_answer:
        user_msg += f"\n\nTavily quick answer: {tavily_answer}"

    try:
        raw: str = (
            await complete_async(
                COORDINATOR_MODEL,
                system=system,
                messages=[{"role": "user", "content": user_msg}],
                max_tokens=1024,
            )
        ).strip()
        parsed: dict = parse_llm_json(raw, caller="web synthesis")
        response = WebSearchSynthesisResponse(
            answer=parsed.get("answer", ""),
            sources=parsed.get("sources", []),
        )
    except LLMParsingError as e:
        logger.warning("Claude synthesis parse failed: %s", e)
        response = _build_fallback(results, tavily_answer)
    except (KeyError, ValueError) as e:
        logger.warning("Claude synthesis schema mismatch: %s", e)
        response = _build_fallback(results, tavily_answer)
    except Exception as e:
        logger.warning("Claude synthesis failed (%s): %s", type(e).__name__, e)
        response = _build_fallback(results, tavily_answer, "Synthesis failed.")

    __span__.set_attribute("synthesis.source_count", len(response.sources))
    return response
