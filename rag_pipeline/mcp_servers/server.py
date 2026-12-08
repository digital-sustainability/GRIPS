"""
Unified MCP Server (port 8005)

Consolidates MCP servers into a single FastMCP instance.
Exposes tools through submodule-specific loggers for traceability.
All tool calls are traced via Phoenix Arize / OpenTelemetry.

Submodules:
  - websearch:     websearch_raw, websearch_with_synthesis
  - pdf_rag:       index_pdf, query_pdf_rag
  - checker:       verify_statement_pairs
"""

from __future__ import annotations

import sys
from pathlib import Path
import asyncio
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from fastmcp import FastMCP
from config import MCP_PORT, CHECKER_VERIFY_CONCURRENCY, OPENSEARCH_SEARCH_MODE, TAVILY_MAX_RESULTS
from shared.phoenix_setup import init_phoenix
from shared.tracing import traced, truncate
from openinference.semconv.trace import SpanAttributes

# Initialize Phoenix tracing in the MCP server process
init_phoenix()

# ── Websearch submodule ───────────────────────────────────────────────────────
from mcp_servers.websearch import raw_search, synthesis
from shared.logging_config import get_logger, log_tool

ws_logger = get_logger("websearch")

from shared.schemas import RagResult, VerificationResult

# ── PDF RAG submodule ────────────────────────────────────────────────────────
from mcp_servers.pdf_rag import indexer

pr_logger = get_logger("pdf-rag")

# ── Checker submodule ────────────────────────────────────────────────────────
from shared.schemas import StatementPair
from mcp_servers.checker.verifier import route_pair
from shared.run_config import set_overrides
from shared.exceptions import LLMParsingError

ck_logger = get_logger("checker")

# ── Initialize unified server ────────────────────────────────────────────────
mcp = FastMCP("unified-mcp")


# ────────────────────────────────────────────────────────────────────────────
# WEBSEARCH SUBMODULE
# ────────────────────────────────────────────────────────────────────────────


@mcp.tool()
@log_tool(ws_logger)
@traced(
    "websearch.raw_search",
    kind="TOOL",
    tracer="mcp-server",
    input="query",
    output=lambda r: f"{r}",
)
async def websearch_raw(
    query: str,
    analysis_id: int,
    max_results: int = TAVILY_MAX_RESULTS,
    search_depth: str = "basic",
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
) -> dict:
    """
    Mode L — Raw Tavily search. Results are indexed into web_rag OpenSearch with chunk_ids.
    """
    result = await raw_search.raw_search(
        query=query,
        max_results=max_results,
        search_depth=search_depth,
        include_domains=include_domains,
        exclude_domains=exclude_domains,
    )
    from mcp_servers.web_rag.indexer import index_web_results
    index_web_results(result.results, analysis_id, query)
    return result.model_dump()


@mcp.tool()
@log_tool(ws_logger)
@traced(
    "websearch.synthesis",
    kind="TOOL",
    tracer="mcp-server",
    input="query",
    output=lambda r: truncate(r.get("answer", ""), 2000),
)
async def websearch_with_synthesis(
    query: str,
    analysis_id: int,
    max_results: int = 50,
    search_depth: str = "advanced",
    system_prompt: str = "",
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
) -> dict:
    """
    Mode M — Tavily search + Claude synthesis. Answer is indexed into web_rag with a chunk_id.
    """
    result = await synthesis.search_and_synthesise(
        query=query,
        max_results=max_results,
        search_depth=search_depth,
        system_prompt=system_prompt,
        include_domains=include_domains,
        exclude_domains=exclude_domains,
    )
    from mcp_servers.web_rag.indexer import index_synthesis_result
    result.chunk_id = index_synthesis_result(result.answer, result.sources, analysis_id, query)
    return result.model_dump()


# ────────────────────────────────────────────────────────────────────────────
# PDF RAG SUBMODULE
# ────────────────────────────────────────────────────────────────────────────


@mcp.tool()
@log_tool(pr_logger)
async def index_pdf(docpath: str) -> dict[str, Any]:
    """
    Parse and index a PDF into OpenSearch on demand.
    """
    n = await indexer.index_pdf(docpath)
    return {"chunks_indexed": n, "docpath": docpath}


@mcp.tool()
@log_tool(pr_logger)
@traced(
    "pdf_rag.query_sector",
    kind="TOOL",
    tracer="mcp-server",
    input="query",
    output=lambda r: f"{len(r.get('chunks', []))} chunks",
)
def query_sector_rag(query: str, topk: int = 5, sector_id: str = "", search_mode: str = OPENSEARCH_SEARCH_MODE) -> dict[str, Any]:
    """Query all indexed PDFs belonging to a sector for relevant chunks."""
    if not sector_id:
        return RagResult(chunks=[]).model_dump()
    chunks = indexer.query_sector(query, topk, sector_id, search_mode=search_mode)
    return RagResult(chunks=chunks).model_dump()


@mcp.tool()
@log_tool(pr_logger)
@traced(
    "pdf_rag.query",
    kind="TOOL",
    tracer="mcp-server",
    input="query",
    output=lambda r: f"{len(r.get('chunks', []))} chunks",
)
async def query_pdf_rag(query: str, topk: int = 5, docpath: str = "", search_mode: str = OPENSEARCH_SEARCH_MODE) -> dict[str, Any]:
    """
    Query a specific indexed PDF for relevant chunks.
    """
    if not docpath:
        return RagResult(chunks=[]).model_dump()

    chunks = await indexer.query_pdf(query, topk, docpath, search_mode=search_mode)
    return RagResult(chunks=chunks).model_dump()


# ────────────────────────────────────────────────────────────────────────────
# CHECKER SUBMODULE
# ────────────────────────────────────────────────────────────────────────────


@mcp.tool()
@log_tool(ck_logger)
@traced(
    "checker.verify_batch",
    kind="CHAIN",
    tracer="mcp-server",
    input=lambda ba: f"{len(ba.get('pairs', []))} pairs",
    output=lambda r: f"verified={len(r.get('verified', []))} rejected={len(r.get('rejected', []))}",
)
async def verify_statement_pairs(pairs: list[dict], overrides: dict | None = None, *, __span__=None) -> dict:
    """
    Verify a batch of statement-source pairs.

    *overrides* is forwarded from the coordinator's run_config so that
    resolve() calls inside the checker (e.g. checker_model) see the same
    per-run values as the rest of the pipeline.
    """
    set_overrides(overrides)
    if __span__:
        __span__.set_attribute("verification.pair_count", len(pairs))
        __span__.set_attribute("verification.concurrency", CHECKER_VERIFY_CONCURRENCY)

    verified, rejected = [], []
    total = len(pairs)
    ck_logger.info("Verifying %d statement pairs …", total)

    semaphore = asyncio.Semaphore(max(CHECKER_VERIFY_CONCURRENCY, 1))

    async def _process_pair(index: int, raw: dict) -> tuple[int, StatementPair, VerificationResult, bool]:
        async with semaphore:
            pair = StatementPair.model_validate(raw)
            try:
                result: VerificationResult = await route_pair(pair)
                return index, pair, result, False
            except LLMParsingError:
                return index, pair, None, True

    tasks = [asyncio.create_task(_process_pair(i, raw)) for i, raw in enumerate(pairs, 1)]
    retry_queue: list[tuple[int, StatementPair]] = []

    for task in asyncio.as_completed(tasks):
        i, pair, result, should_retry = await task

        if should_retry:
            retry_queue.append((i, pair))
            ck_logger.warning(
                "[%d/%d] !  queued for retry (LLMParsingError) — %s",
                i,
                total,
                pair.statement[:20],
            )
            continue

        if result.statement_true:
            verified.append(result.model_dump())
        else:
            rejected.append(result.model_dump())

        ck_logger.info(
            "[%d/%d] %s  verified=%d rejected=%d  — %s",
            i,
            total,
            "✓" if result.statement_true else "✗",
            len(verified),
            len(rejected),
            pair.statement[:20],
        )

    if retry_queue:
        ck_logger.info("Retrying %d pairs once after LLMParsingError …", len(retry_queue))
        retry_tasks = [
            asyncio.create_task(_process_pair(i, pair.model_dump()))
            for i, pair in retry_queue
        ]
        for task in asyncio.as_completed(retry_tasks):
            i, pair, result, should_retry = await task
            if should_retry:
                ck_logger.warning(
                    "[%d/%d] !  retry failed (LLMParsingError) — %s",
                    i,
                    total,
                    pair.statement[:20],
                )
                rejected.append(
                    VerificationResult(
                        pair_id=pair.pair_id,
                        statement=pair.statement,
                        source_path=pair.source_path,
                        chunk_id=pair.chunk_id,
                        statement_true=False,
                        reason="LLM parsing failed after retry",
                    ).model_dump()
                )
                continue

            if result.statement_true:
                verified.append(result.model_dump())
            else:
                rejected.append(result.model_dump())

            ck_logger.info(
                "[%d/%d] %s  verified=%d rejected=%d  — %s",
                i,
                total,
                "✓" if result.statement_true else "✗",
                len(verified),
                len(rejected),
                pair.statement[:20],
            )

    return {"verified": verified, "rejected": rejected}


# ────────────────────────────────────────────────────────────────────────────
# STARTUP
# ────────────────────────────────────────────────────────────────────────────


if __name__ == "__main__":
    from shared.embedder import warm_up

    ck_logger.info("Starting unified MCP server on port %d", MCP_PORT)
    warm_up()  # pre-load embedding model before accepting requests
    mcp.run(transport="streamable-http", host="0.0.0.0", port=MCP_PORT)
