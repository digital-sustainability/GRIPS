"""
Raw web search via Tavily — Mode L.

Returns structured results without LLM synthesis.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[3]))

import json

import httpx

from shared.schemas import WebSearchRawResponse, WebSearchResult
from shared.logging_config import get_logger
from shared.tracing import traced, set_retrieval_documents
from shared.exceptions import NetworkError
from config import TAVILY_MAX_RESULTS
from shared.run_config import resolve

logger = get_logger("websearch")

TAVILY_API_URL = "https://api.tavily.com/search"


@traced(
    "websearch.raw_search",
    kind="RETRIEVER",
    tracer="websearch",
    input="query",
    output=lambda r: f"{len(r.results)} results",
    arg_attrs={"tavily.max_results": "max_results", "tavily.search_depth": "search_depth"},
)
async def raw_search(
    query: str,
    max_results: int | None = None,
    search_depth: str = "basic",
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
    *,
    __span__=None,
) -> WebSearchRawResponse:
    """Search the web with Tavily and return raw results."""
    if max_results is None:
        max_results = resolve("tavily_max_results", TAVILY_MAX_RESULTS)
    data: dict = await _tavily_search(
        query=query,
        max_results=max_results,
        search_depth=search_depth,
        include_domains=include_domains,
        exclude_domains=exclude_domains,
    )
    results: list[WebSearchResult] = [
        WebSearchResult(
            title=r.get("title", ""),
            url=r.get("url", ""),
            content=r.get("content", ""),
            score=r.get("score", 0.0),
        )
        for r in data.get("results", [])
    ]

    __span__.set_attribute("tavily.result_count", len(results))
    set_retrieval_documents(
        __span__,
        results,
        content_fn=lambda r: r.content,
        score_fn=lambda r: r.score,
        id_fn=lambda r: r.url,
    )

    return WebSearchRawResponse(query=query, results=results)


def _format_sources(results: list[dict]) -> str:
    """Format Tavily results into a compact numbered list for Claude prompts."""
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"[{i}] {r.get('title', 'No title')}")
        lines.append(f"    URL: {r.get('url', '')}")
        content = r.get("content", "").strip()
        if content:
            lines.append(f"    Excerpt: {content[:600]}")
        lines.append("")
    return "\n".join(lines)


async def _tavily_search(
    query: str,
    max_results: int,
    search_depth: str,
    include_domains: list[str] | None,
    exclude_domains: list[str] | None,
) -> dict:
    """Call Tavily API to retrieve raw search results."""
    from config import TAVILY_API_KEY

    if not TAVILY_API_KEY:
        raise NetworkError("TAVILY_API_KEY is not set in .env")

    payload: dict = {
        "api_key": TAVILY_API_KEY,
        "query": query,
        "max_results": max_results,
        "search_depth": search_depth,
        "include_answer": False,
        "include_raw_content": False,
    }
    if include_domains:
        payload["include_domains"] = include_domains
    if exclude_domains:
        payload["exclude_domains"] = exclude_domains

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(TAVILY_API_URL, json=payload)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as e:
        logger.error(
            "Tavily API error (HTTP %d): %s",
            e.response.status_code,
            e.response.text[:200],
        )
        raise NetworkError(f"Tavily API HTTP {e.response.status_code}") from e
    except httpx.TimeoutException as e:
        logger.error("Tavily request timeout after 30s")
        raise NetworkError("Tavily request timeout") from e
    except httpx.RequestError as e:
        logger.error("Tavily network error: %s", str(e))
        raise NetworkError(f"Tavily connection failed: {str(e)}") from e
    except json.JSONDecodeError as e:
        logger.error(
            "Tavily response is not valid JSON at position %d: %s", e.pos, e.msg
        )
        raise NetworkError("Tavily returned invalid JSON") from e
