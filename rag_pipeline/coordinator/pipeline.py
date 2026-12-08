"""
Deterministic Pipeline Orchestrator.

Enforces the exact waterfall from the architecture diagram using explicit Python
control flow — Claude is only invoked at three decision points:
  1. Gap analysis (borderline cases)
  2. Statement extraction
  3. Query optimization (retries)

All MCP server calls use fastmcp.Client over HTTP.
Tracing is handled by @traced decorators — all spans nest automatically under
the ``pipeline.run`` root span owned by RunTracer.
"""

from __future__ import annotations

import asyncio
import json
import sys
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parents[2]))

from fastmcp import Client
from config import (
    MCP_URL,
    MIN_VERIFIED_PAIRS,
    MAX_RETRIES,
    RAG_TOP_K,
    TAVILY_MAX_RESULTS,
    USE_RERANKER,
    OPENSEARCH_SEARCH_MODE,
    GENERATOR_STRATEGY,
    CROSS_SECTOR_ID, CROSS_SECTOR_TOP_K,
)
from shared.schemas import (
    PipelineRequest,
    PipelineOutput,
    RagChunk,
    MergedRagResult,
    GapAnalysis,
    WebSearchRawResponse,
    WebSearchSynthesisResponse,
    StatementPair,
    VerificationResult,
    FailedSource,
)
from shared.logging_config import get_logger
from shared.run_tracer import RunTracer, _safe_json
from shared.tracing import traced
from opentelemetry import trace
from openinference.semconv.trace import SpanAttributes
from shared.exceptions import LLMParsingError
from shared.llm_client import reset_call_count
from coordinator.gap_analyzer import analyze_gap
from coordinator.query_optimizer import optimize_query
from coordinator.generation.generator_base import get_generator, GeneratorInput
from coordinator.statement_extractor import extract_statement_pairs


from shared.run_config import set_overrides, resolve, get_overrides, set_analysis_id, get_analysis_id
from shared.sse_decorator import sse_step
from shared.sse_context import emit_sse

logger = get_logger("coordinator")

_mcp_client_var: ContextVar = ContextVar("_mcp_client", default=None)


async def _mcp_call(tool: str, params: dict) -> dict:
    """Call an MCP tool using the shared per-run client and return parsed JSON."""
    client = _mcp_client_var.get()
    if client is None:
        raise RuntimeError("No MCP client active — must be called within run_pipeline")
    result = await client.call_tool(tool, params)
    return json.loads(_tool_text(result))


def _tool_text(result: Any) -> str:
    """
    Extract the JSON text from a fastmcp call_tool result.
    Handles both older (list) and newer (CallToolResult with .content) return shapes.
    """
    if hasattr(result, "content"):
        return result.content[0].text
    return result[0].text


async def run_pipeline(request: PipelineRequest) -> PipelineOutput:
    """Run the full RAG-verify-generate pipeline for a single request.

    Args:
        request: Prompt, document list, sector, and per-run overrides.

    Returns:
        PipelineOutput containing verified statement pairs and the structured
        procurement criteria JSON.
    """
    reset_call_count()
    set_overrides(request.overrides)
    set_analysis_id(request.analysis_id)
    parent_span = trace.get_current_span()

    async with Client(MCP_URL) as mcp:
        _mcp_client_var.set(mcp)
        return await _run_pipeline_inner(request, parent_span)


async def _run_pipeline_inner(request: PipelineRequest, parent_span) -> PipelineOutput:
    with RunTracer(request.prompt, parent_span=parent_span) as run_ctx:
        request.run_dir = run_ctx.run_dir
        if request.skip_rag:
            # ── Demo mode: skip RAG, go straight to web search ────────────
            logger.info("skip_rag=True — skipping retrieval and gap analysis")
            merged = MergedRagResult(chunks=[], avg_similarity=0.0)
            gap = GapAnalysis(sufficient=False, avg_similarity=0.0, reason="skip_rag enabled")
            web_raw, web_synth = await _step_websearch(gap, request.prompt)
        else:
            # ── Step 1: Parallel RAG retrieval ────────────────────────────
            all_chunks = await _retrieve_all(request)
            merged = await _merge_and_sort(all_chunks, request.prompt, run_dir=run_ctx.run_dir)

            # ── Step 2: Intelligence Gate ─────────────────────────────────
            gap = _step_gap_analysis(merged, request.prompt)

            # ── Step 3: Web search if insufficient ────────────────────────
            web_raw, web_synth = await _step_websearch(gap, request.prompt)

        # ── Step 4: Extract statement-source pairs (with retry) ───────────
        pairs, retry_count = await _step_extract(
            request.prompt, merged, web_raw, web_synth
        )

        # ── Step 5: Verify with retry loop ────────────────────────────────
        verified, pairs = await _step_verify(
            request.prompt, pairs, merged, retry_count
        )

        # ── Step 6: Persist verified statements ───────────────────────────
        _persist_verified(verified, run_ctx)

        # ── Step 7: Generate JSON for final ─────────
        json_raw = _step_generate_json(request.prompt, verified, run_ctx=run_ctx, sector=request.sector)

        # ── Final: return structured output (no Excel generation) ─────────
        return PipelineOutput(
            verified_pairs=verified,
            verified_count=len(verified),
            total_pairs=len(pairs),
            structured_result=json_raw,
        )


# ── Step helpers ─────────────────────────────────────────────────────────────


@sse_step(
    "gap_analysis",
    before="Analyzing knowledge gaps…",
    after=lambda r: f"Gap: {'sufficient' if r.sufficient else 'insufficient'} — {r.reason}",
    after_data=lambda r: {"sufficient": r.sufficient, "avg_similarity": r.avg_similarity},
)
@traced(
    "gap_analysis",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: _safe_json({
        "avg_similarity": ba["merged"].avg_similarity,
        "chunk_count": len(ba["merged"].chunks),
    }),
)
def _step_gap_analysis(
    merged: MergedRagResult, prompt: str, *, __span__=None
) -> GapAnalysis:
    gap: GapAnalysis = analyze_gap(merged, prompt)
    if __span__:
        __span__.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            _safe_json({
                "sufficient": gap.sufficient,
                "avg_similarity": gap.avg_similarity,
                "reason": gap.reason,
            }),
        )
    return gap


@sse_step(
    "web_search",
    before="Searching the web for additional context…",
    after=lambda r: (
        f"Found {len(r[0].results)} web results"
        if r[0]
        else "Web search skipped (RAG context was sufficient)"
    ),
    after_data=lambda r: {"result_count": len(r[0].results)} if r[0] else None,
)
@traced(
    "coordinator.websearch",
    kind="CHAIN",
    tracer="rag-pipeline",
    input="prompt",
)
async def _step_websearch(
    gap: GapAnalysis, prompt: str, *, __span__=None
) -> tuple[WebSearchRawResponse | None, WebSearchSynthesisResponse | None]:
    if gap.sufficient:
        return None, None

    max_results = resolve("tavily_max_results", TAVILY_MAX_RESULTS)
    search_query: str = optimize_query(prompt, [], retry_count=1)
    web_raw: WebSearchRawResponse = await _websearch_raw(search_query, max_results=max_results)

    # Retry with optimized query if Tavily returned zero results
    if not web_raw.results:
        logger.info("Zero results for '%s', optimizing query and retrying", search_query)
        search_query = optimize_query(prompt, [], retry_count=2)
        web_raw = await _websearch_raw(search_query, max_results=max_results)

    if __span__:
        __span__.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            _safe_json({"query": search_query, "result_count": len(web_raw.results)}),
        )
    return web_raw, None


@sse_step(
    "extraction",
    before="Extracting statement-source pairs…",
    after=lambda r: (
        f"Extracted {len(r[0])} statement pairs"
        + (f" ({r[1]} retries)" if r[1] else "")
    ),
    after_data=lambda r: {"pair_count": len(r[0]), "retry_count": r[1]},
)
@traced(
    "coordinator.extract",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: _safe_json({
        "rag_chunks": len(ba["merged"].chunks),
        "web_results": len(ba["web_raw"].results) if ba["web_raw"] else 0,
    }),
)
async def _step_extract(
    prompt: str,
    merged: MergedRagResult,
    web_raw: WebSearchRawResponse | None,
    web_synth: WebSearchSynthesisResponse | None,
    *,
    __span__=None,
) -> tuple[list[StatementPair], int]:
    web_count = len(web_raw.results) if web_raw else 0
    emit_sse(
        "progress",
        f"Extracting statement pairs from {len(merged.chunks)} chunks + {web_count} web results…",
        step="extraction",
    )
    pairs = _safe_extract(prompt, merged.chunks, web_raw, web_synth)
    if __span__:
        __span__.set_attribute("extract.pair_count", len(pairs))

    retry_count: int = 0
    max_retries = resolve("max_retries", MAX_RETRIES)
    while len(pairs) == 0 and retry_count < max_retries:
        retry_count += 1
        logger.warning(
            "No statement pairs extracted, triggering web search retry (%d/%d)",
            retry_count,
            max_retries,
        )
        emit_sse(
            "progress",
            f"No pairs extracted — triggering new web search (retry {retry_count}/{max_retries})…",
            step="extraction",
        )
        search_query: str = optimize_query(prompt, [], retry_count=retry_count)
        web_raw = await _websearch_raw(search_query, max_results=resolve("tavily_max_results", TAVILY_MAX_RESULTS))
        emit_sse(
            "progress",
            f"Re-extracting statement pairs from {len(merged.chunks)} chunks + {len(web_raw.results)} web results…",
            step="extraction",
        )
        pairs = _safe_extract(prompt, merged.chunks, web_raw, web_synth)
        if __span__:
            __span__.set_attribute("extract.retry_count", retry_count)
            __span__.set_attribute("extract.pair_count", len(pairs))

    if __span__:
        __span__.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            _safe_json({"pair_count": len(pairs), "retries": retry_count}),
        )
    return pairs, retry_count


@sse_step(
    "verification",
    before=lambda ba: f"Verifying {len(ba['pairs'])} statement pairs…",
    after=lambda r: f"Verified {len(r[0])} of {len(r[1])} statements",
    after_data=lambda r: {"verified_count": len(r[0]), "total_pairs": len(r[1])},
)
@traced(
    "coordinator.verify_loop",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: _safe_json({"pair_count": len(ba["pairs"])}),
)
async def _step_verify(
    prompt: str,
    pairs: list[StatementPair],
    merged: MergedRagResult,
    retry_count: int,
    *,
    __span__=None,
) -> tuple[list[VerificationResult], list[StatementPair]]:
    pass_num: int = 0
    min_verified_pairs = resolve("min_verified_pairs", MIN_VERIFIED_PAIRS)
    max_retries = resolve("max_retries", MAX_RETRIES)
    while True:
        pass_num += 1
        emit_sse("progress", f"Verification pass {pass_num} — verifying {len(pairs)} pairs…", step="verification")
        verified, rejected = await _verify(pairs)
        emit_sse("progress", f"Pass {pass_num}: {len(verified)} verified, {len(rejected)} rejected", step="verification")

        if len(verified) >= min_verified_pairs:
            break

        if retry_count >= max_retries:
            logger.warning("Max retries exhausted (%d/%d)", retry_count, max_retries)
            emit_sse("progress", f"Max retries reached — proceeding with {len(verified)} verified pairs", step="verification")
            break

        failed_sources: list[FailedSource] = [
            FailedSource(
                url=r.url,
                statement=r.statement,
                reason=r.reason or "verification failed",
            )
            for r in rejected
        ]

        retry_count += 1
        emit_sse(
            "progress",
            f"Insufficient verified pairs ({len(verified)}/{min_verified_pairs}) — fetching additional context (retry {retry_count})…",
            step="verification",
        )
        search_query: str = optimize_query(
            prompt, failed_sources, retry_count=retry_count
        )
        web_synth: WebSearchSynthesisResponse = await _websearch_synthesis(
            search_query
        )

        new_pairs: list[StatementPair] = _safe_extract(
            prompt, merged.chunks, None, web_synth
        )
        if new_pairs:
            pairs = new_pairs

    if __span__:
        __span__.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            _safe_json({"verified": len(verified), "rejected": len(rejected), "passes": pass_num}),
        )
    return verified, pairs


@traced(
    "coordinator.persist_verified",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: _safe_json({"verified_count": len(ba["verified"])})
)
def _persist_verified(
    verified: list[VerificationResult], run_ctx: RunTracer, *, __span__=None
) -> None:
    filepath = run_ctx.run_dir / "verified.txt"
    lines = [
        "RAG Pipeline — Verified Statements",
        f"Run ID : {run_ctx.run_id}",
        f"Prompt : {run_ctx.prompt}",
        f"Date   : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Count  : {len(verified)}",
        "=" * 62,
        "",
    ]
    for i, v in enumerate(verified, 1):
        lines.append(f"[{i}] {v.statement}")
        if v.url:
            lines.append(f"    Source     : {v.url}")
        if v.chunk_id:
            lines.append(f"    Chunk ID   : {v.chunk_id}")
        lines.append(
            f"    Confidence : {v.confidence:.2f}"
            if v.confidence is not None
            else "    Confidence : N/A"
        )
        lines.append("")

    text_block = "\n".join(lines)
    filepath.write_text(text_block, encoding="utf-8")
    if __span__:
        __span__.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            _safe_json({"path": str(filepath), "verified.txt": text_block[:1800]}),
        )


@traced(
    "coordinator.table_generated",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: _safe_json({"verified_count": len(ba["verified"])}),
)
def _write_table_generated(
    verified: list[VerificationResult], run_ctx: RunTracer, *, __span__=None
) -> None:
    """Write table_generated.txt and capture the contents in a span for tracing."""
    filepath = run_ctx.run_dir / "table_generated.txt"
    headers = ["Idx", "Statement", "Source", "Confidence"]
    rows: list[str] = []
    rows.append("\t".join(headers))
    for i, v in enumerate(verified, 1):
        source = v.url or v.source_path or "N/A"
        rows.append(
            "\t".join([
                f"V{i}",
                v.statement,
                source,
                f"{(v.confidence or 0.0):.2f}",
            ])
        )

    text_block = "\n".join(rows)
    filepath.write_text(text_block, encoding="utf-8")
    if __span__:
        __span__.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            _safe_json({"path": str(filepath), "table_generated.txt": text_block[:1800]}),
        )


@sse_step(
    "generation",
    before="Generating structured criteria output…",
    after=lambda r: f"Generated {len(r)} criteria rows",
    after_data=lambda r: {"row_count": len(r)},
)
@traced(
    "coordinator.generate_json",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: _safe_json({"verified_count": len(ba["verified"])}),
)
def _step_generate_json(
    prompt: str,
    verified: list[VerificationResult],
    run_ctx: RunTracer | None = None,
    *,
    sector: str | None = None,
    __span__=None,
) -> list[Any]:
    strategy = resolve("generator_strategy", GENERATOR_STRATEGY)
    logger.info("Using generator strategy: %s", strategy)
    generator = get_generator(strategy)
    inp = GeneratorInput(
        prompt=prompt,
        sector=sector,
        verified=verified,
        run_dir=run_ctx.run_dir if run_ctx else None,
    )
    # NOTE: ToT generators (tot_bfs, reverse_tot_bfs) call asyncio.run() internally.
    # This works from the streaming path (run_in_executor gives a thread without a running loop)
    # but will raise RuntimeError if called from this sync function inside an async context.
    # Use the /run-pipeline-stream endpoint when using ToT strategies.
    json_text = generator.generate(inp)
    if run_ctx is not None:
        with open(run_ctx.run_dir / "generated.json", "w", encoding="utf-8") as f:
            f.write(json_text)
    json_part = json.loads(json_text)
    if __span__:
        __span__.set_attribute(SpanAttributes.OUTPUT_VALUE, _safe_json(json_part))
    return json_part


@sse_step(
    "retrieval",
    before=lambda ba: f"Sector RAG ({ba['sector_id']}): {ba['query'][:60]}",
    after=lambda r: f"Got {len(r)} chunks from sector documents",
    after_data=lambda r: {"chunk_count": len(r)},
)
@traced(
    "mcp.query_sector_rag",
    kind="RETRIEVER",
    tracer="rag-pipeline",
    input="query",
    arg_attrs={"pdf.sector_id": "sector_id"},
)
async def _query_sector_rag(query: str, topk: int, sector_id: str, *, __span__=None) -> list[RagChunk]:
    search_mode = resolve("search_mode", OPENSEARCH_SEARCH_MODE)
    emit_sse("progress", f"Querying sector knowledge base: {sector_id} (top-{topk})…", step="retrieval")
    data = await _mcp_call("query_sector_rag", {"query": query, "topk": topk, "sector_id": sector_id, "search_mode": search_mode})
    chunks = [RagChunk.model_validate(c) for c in data["chunks"]]
    if __span__:
        __span__.set_attribute("retrieval.document_count", len(chunks))
    return chunks


@sse_step(
    "retrieval",
    before=lambda ba: f"PDF RAG ({Path(ba['docpath']).name}): {ba['query'][:60]}",
    after=lambda r: f"Got {len(r)} chunks from PDF",
    after_data=lambda r: {"chunk_count": len(r)},
)
@traced(
    "mcp.query_uploading_pdf_rag",
    kind="RETRIEVER",
    tracer="rag-pipeline",
    input="query",
    arg_attrs={"pdf.docpath": "docpath"},
)
async def _query_pdf_rag(query: str, topk: int, docpath: str, *, __span__=None) -> list[RagChunk]:
    filename = Path(docpath).name
    search_mode = resolve("search_mode", OPENSEARCH_SEARCH_MODE)
    emit_sse("progress", f"Indexing & embedding uploaded document: {filename} (top-{topk})…", step="retrieval")
    data = await _mcp_call("query_pdf_rag", {"query": query, "topk": topk, "docpath": docpath, "search_mode": search_mode})
    if __span__:
        __span__.set_attribute("retrieval.document_count", len(data["chunks"]))
    return [RagChunk.model_validate(c) for c in data["chunks"]]


@sse_step(
    "web_search",
    before=lambda ba: f"Web search: {ba['query'][:100]}",
    after=lambda r: f"Got {len(r.results)} web results",
    after_data=lambda r: {"result_count": len(r.results)},
)
@traced(
    "mcp.websearch_raw",
    kind="TOOL",
    tracer="rag-pipeline",
    input="query",
    output=lambda r: f"{len(r.results)} results",
)
async def _websearch_raw(
    query: str, max_results: int | None = None
) -> WebSearchRawResponse:
    if max_results is None:
        max_results = resolve("tavily_max_results", TAVILY_MAX_RESULTS)
    emit_sse("progress", f"Calling Tavily search API (max {max_results} results)…", step="web_search")
    data = await _mcp_call("websearch_raw", {
        "query": query,
        "analysis_id": get_analysis_id(),
        "max_results": max_results,
        "search_depth": "basic",
    })
    return WebSearchRawResponse.model_validate(data)


@sse_step(
    "web_search",
    before=lambda ba: f"Web synthesis: {ba['query'][:100]}",
    after=lambda r: f"Got {len(r.sources)} synthesized sources",
    after_data=lambda r: {"source_count": len(r.sources)},
)
@traced(
    "mcp.websearch_synthesis",
    kind="TOOL",
    tracer="rag-pipeline",
    input="query",
    output=lambda r: f"{len(r.sources)} sources",
)
async def _websearch_synthesis(query: str, max_results: int = 5) -> WebSearchSynthesisResponse:
    emit_sse("progress", f"Synthesizing web results with LLM (query: {query[:80]}…)", step="web_search")
    data = await _mcp_call("websearch_with_synthesis", {
        "query": query,
        "analysis_id": get_analysis_id(),
        "max_results": max_results,
        "search_depth": "advanced",
        "system_prompt": (
            "Gib eine detaillierte sachliche Antwort mit spezifischen Zitaten "
            "aus offiziellen EU-Regulierungsquellen und Schweizer Beschaffungsrecht."
        ),
    })
    return WebSearchSynthesisResponse.model_validate(data)


@sse_step(
    "verification",
    before=lambda ba: f"Verifying {len(ba['pairs'])} pairs…",
    after=lambda r: f"Verified {len(r[0])}, rejected {len(r[1])}",
    after_data=lambda r: {"verified": len(r[0]), "rejected": len(r[1])},
)
@traced(
    "mcp.verify",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: f"{len(ba['pairs'])} pairs",
)
async def _verify(
    pairs: list[StatementPair], *, __span__=None
) -> tuple[list[VerificationResult], list[VerificationResult]]:
    emit_sse("progress", f"Sending {len(pairs)} pairs to checker service…", step="verification")
    data = await _mcp_call("verify_statement_pairs", {"pairs": [p.model_dump() for p in pairs], "overrides": get_overrides()})
    verified = [VerificationResult.model_validate(v) for v in data["verified"]]
    rejected = [VerificationResult.model_validate(r) for r in data["rejected"]]
    if __span__:
        __span__.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            _safe_json({"verified": len(verified), "rejected": len(rejected)}),
        )
    return verified, rejected


# ── Merge helpers ─────────────────────────────────────────────────────────────


@sse_step(
    "Parallel RAG Retrieval",
    before="Querying all RAG sources in parallel…",
    after=lambda r: f"Retrieved {len(r)} raw chunks from parallel RAG",
    after_data=lambda r: {"raw_chunk_count": len(r)},
)
@traced(
    "coordinator.retrieve",
    kind="CHAIN",
    tracer="rag-pipeline",
    output=lambda r: f"{len(r)} chunks",
)
async def _retrieve_all(request: PipelineRequest, *, __span__=None) -> list[RagChunk]:
    if __span__:
        __span__.set_attribute("retrieve.doc_count", len(request.doclist))
    topk = resolve("rag_top_k", RAG_TOP_K)
    use_reranker: bool = resolve("use_reranker", USE_RERANKER)
    fetch_k = topk * 2 if use_reranker else topk

    doc_count = len(request.doclist)
    parts = []
    if request.sector:
        parts.append(f"sector '{request.sector}'")
    if doc_count:
        parts.append(f"{doc_count} uploaded document{'s' if doc_count != 1 else ''}")
    source_desc = " + ".join(parts) or "documents"
    emit_sse("progress", f"Launching parallel retrieval from {source_desc}…", step="retrieval")

    cross_fetch_k = CROSS_SECTOR_TOP_K * 2 if use_reranker else CROSS_SECTOR_TOP_K

    tasks: list = []
    cross_sector_task_indices: set[int] = set()
    if request.sector:
        tasks.append(_query_sector_rag(request.prompt, topk=fetch_k, sector_id=request.sector))
        if request.sector != CROSS_SECTOR_ID:
            cross_sector_task_indices.add(len(tasks))
            tasks.append(_query_sector_rag(request.prompt, topk=cross_fetch_k, sector_id=CROSS_SECTOR_ID))
    for docpath in request.doclist:
        tasks.append(
            _query_pdf_rag(request.prompt, topk=fetch_k, docpath=docpath)
        )

    if not tasks:
        logger.warning(
            "No RAG tasks queued — sector=%r doclist=%r. Proceeding with empty retrieval context.",
            request.sector,
            request.doclist,
        )

    results = await asyncio.gather(*tasks, return_exceptions=True)

    all_chunks: list[RagChunk] = []
    for idx, r in enumerate(results):
        if isinstance(r, Exception):
            logger.warning("RAG retrieval task failed [%s]: %s", type(r).__name__, r)
        elif isinstance(r, list):
            if idx in cross_sector_task_indices:
                for chunk in r:
                    chunk.metadata["cross_sector"] = True
            all_chunks.extend(r)

    seen: set[str] = set()
    deduped: list[RagChunk] = []
    for chunk in all_chunks:
        key = chunk.chunk_id if chunk.chunk_id else chunk.chunk
        if key not in seen:
            seen.add(key)
            deduped.append(chunk)

    return deduped


async def _merge_and_sort(chunks: list[RagChunk], query: str, run_dir: Path | None = None) -> MergedRagResult:
    if not chunks:
        return MergedRagResult(chunks=[], avg_similarity=0.0)
    avg = sum(c.score for c in chunks) / len(chunks)
    sorted_chunks = sorted(chunks, key=lambda c: c.score, reverse=True)
    use_reranker: bool = resolve("use_reranker", USE_RERANKER)

    if use_reranker:
        from shared.reranker import rerank_chunks
        logger.info("Reranker enabled — reranking %d chunks", len(sorted_chunks))
        sorted_chunks = await rerank_chunks(query, sorted_chunks, run_dir=run_dir)
        topk = resolve("rag_top_k", RAG_TOP_K)
        main = [c for c in sorted_chunks if not c.metadata.get("cross_sector")][:topk]
        cross = [c for c in sorted_chunks if c.metadata.get("cross_sector")][:CROSS_SECTOR_TOP_K]
        sorted_chunks = main + cross
        logger.info("Reranker: kept %d main + %d cross-sector chunks", len(main), len(cross))

    return MergedRagResult(chunks=sorted_chunks, avg_similarity=round(avg, 4))


@sse_step(
    "retrieval",
    before="Starting RAG retrieval…",
    after=lambda r: (
        f"Retrieved {len(r.chunks)} chunks (avg similarity: {r.avg_similarity:.2f})"
    ),
    after_data=lambda r: {
        "chunk_count": len(r.chunks),
        "avg_similarity": r.avg_similarity,
    },
)
async def _retrieve_and_merge(request: PipelineRequest) -> MergedRagResult:
    """Retrieve from all RAG sources and merge/sort into a single result."""
    all_chunks: list[RagChunk] = await _retrieve_all(request)
    return await _merge_and_sort(all_chunks, request.prompt, run_dir=request.run_dir)

def _safe_extract(
    prompt: str,
    chunks: list[RagChunk],
    web_raw: WebSearchRawResponse | None,
    web_synth: WebSearchSynthesisResponse | None,
) -> list[StatementPair]:
    try:
        return extract_statement_pairs(prompt, chunks, web_raw, web_synth)
    except LLMParsingError as e:
        logger.error(
            "Statement extraction failed — LLM response could not be parsed: %s", str(e)
        )
        return []
