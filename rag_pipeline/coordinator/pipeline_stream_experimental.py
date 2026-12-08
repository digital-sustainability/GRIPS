"""
Experimental streaming pipeline: Generate-then-Verify.

Shares the RAG retrieval, gap analysis, and web search steps with the standard
pipeline. Then goes directly to JSON generation from raw chunks (skipping
statement extraction and statement-level verification). After generation, runs a
post-hoc verification pass: each Zuschlagskriterium row is checked against its
source chunks by the checker model.

SSE event sequence:
  retrieval        step_start / step_complete
  gap_analysis     step_start / step_complete
  web_search       step_start / step_complete (or skipped)
  generation       step_start / progress / step_complete
  row_verification step_start / per-row progress / step_complete
  complete         { structured_result, row_verifications }
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import queue
from typing import Any, AsyncGenerator

from shared.logging_config import get_logger

logger = get_logger(__name__)

from opentelemetry import trace

from shared.schemas import (
    GapAnalysis,
    MergedRagResult,
    PipelineRequest,
    RowVerificationResult,
)
from shared.run_tracer import RunTracer
from shared.run_config import set_overrides, set_analysis_id, resolve
from shared.llm_client import reset_call_count, get_token_usage
from shared.sse_context import set_sse_queue, emit_sse, _format_sse
from fastmcp import Client
from config import MCP_URL
from coordinator.pipeline import (
    _retrieve_and_merge,
    _step_gap_analysis,
    _step_websearch,
    _mcp_client_var,
)
from coordinator.pipeline_stream import _Step
from coordinator.generation.generator_base import get_generator, GeneratorInput
from config import GENERATOR_STRATEGY

from coordinator.row_verifier import verify_rows


async def run_pipeline_stream_experimental(
    request: PipelineRequest,
    parent_span: trace.Span | None = None,
) -> AsyncGenerator[str, None]:
    """Async generator that yields SSE events for the experimental pipeline."""
    logger.info("Starting experimental pipeline")
    reset_call_count()
    set_overrides(request.overrides)
    set_analysis_id(request.analysis_id)

    q: queue.Queue = queue.Queue()
    set_sse_queue(q)

    loop = asyncio.get_running_loop()

    if parent_span is None:
        parent_span = trace.get_current_span()

    _mcp = Client(MCP_URL)
    await _mcp.__aenter__()
    _mcp_client_var.set(_mcp)
    try:
        with RunTracer(request.prompt, parent_span=parent_span) as run_ctx:
            request.run_dir = run_ctx.run_dir
            emit_sse("run_started", "Run initialized", data={"run_id": run_ctx.run_id})
            row_verifications: list[RowVerificationResult] = []
            json_rows: list[Any] = []
            try:
                # ── Step 1: RAG retrieval ─────────────────────────────────────
                if request.skip_rag:
                    merged: MergedRagResult = MergedRagResult(chunks=[], avg_similarity=0.0)
                    gap: GapAnalysis = GapAnalysis(
                        sufficient=False,
                        avg_similarity=0.0,
                        reason="skip_rag enabled",
                    )
                    emit_sse("step_complete", "RAG retrieval skipped (skip_rag=True)", step="retrieval")
                    while not q.empty():
                        yield q.get_nowait()
                else:
                    s = _Step(_retrieve_and_merge(request), q)
                    async for event in s:
                        yield event
                    merged = s.result

                    # ── Step 2: Gap analysis ──────────────────────────────────
                    ctx = contextvars.copy_context()
                    s = _Step(loop.run_in_executor(None, lambda: ctx.run(_step_gap_analysis, merged, request.prompt)), q)
                    async for event in s:
                        yield event
                    gap = s.result

                # ── Step 3: Web search ────────────────────────────────────────
                s = _Step(_step_websearch(gap, request.prompt), q)
                async for event in s:
                    yield event
                web_raw, _web_synth = s.result

                # ── Step 4: Generate JSON directly from chunks ────────────────
                emit_sse(
                    "step_start",
                    "Generating structured criteria (experimental: direct from chunks)…",
                    step="generation",
                )
                while not q.empty():
                    yield q.get_nowait()

                strategy = resolve("generator_strategy", GENERATOR_STRATEGY)
                logger.info("Using generator strategy: %s", strategy)
                generator = get_generator(strategy)
                gen_input = GeneratorInput(
                    prompt=request.prompt,
                    sector=request.sector,
                    chunks=merged.chunks,
                    web_raw=web_raw,
                    run_dir=run_ctx.run_dir,
                )
                s = _Step(generator.async_generate(gen_input), q)
                async for event in s:
                    yield event
                json_rows = json.loads(s.result)

                emit_sse(
                    "step_complete",
                    f"Generated {len(json_rows)} criteria rows",
                    step="generation",
                    data={"rows_generated": len(json_rows)},
                )
                while not q.empty():
                    yield q.get_nowait()

                # ── Step 5: Post-generation row verification ──────────────────
                emit_sse(
                    "step_start",
                    f"Verifying {len(json_rows)} generated rows against source chunks…",
                    step="row_verification",
                )
                while not q.empty():
                    yield q.get_nowait()

                s = _Step(verify_rows(json_rows), q)
                async for event in s:
                    yield event
                row_verifications = s.result

                grounded_count = sum(1 for r in row_verifications if r.grounded)
                emit_sse(
                    "step_complete",
                    f"Verification: {grounded_count}/{len(row_verifications)} rows grounded",
                    step="row_verification",
                    data={"grounded": grounded_count, "total": len(row_verifications)},
                )
                while not q.empty():
                    yield q.get_nowait()

                # ── Keep only grounded rows ───────────────────────────────────
                verif_by_id = {r.kriterium_id: r for r in row_verifications}
                grounded_rows = []
                for row in json_rows:
                    kid = str(row.get("kriteriumId", ""))
                    verif = verif_by_id.get(kid)
                    if verif is not None and verif.grounded:
                        grounded_rows.append(row)
                    else:
                        reason = verif.reason if verif else "no verification result"
                        logger.debug("Ungrounded row: kriteriumId=%s reason=%s", kid, reason)

                run_ctx.close(verified_count=grounded_count, total_pairs=len(json_rows))
                usage = get_token_usage()
                emit_sse("token_usage", "Token usage for this run", data={
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "total_tokens": usage.total,
                    "cached_tokens": usage.cached_tokens,
                    "cache_write_tokens": usage.cache_write_tokens,
                    "cost_usd": usage.cost_usd,
                })
                emit_sse(
                    "complete",
                    "Experimental pipeline completed successfully",
                    data={
                        "structured_result": grounded_rows,
                        "row_verifications": [r.model_dump() for r in row_verifications],
                    },
                )
                while not q.empty():
                    yield q.get_nowait()

            except Exception as exc:  # noqa: BLE001
                logger.exception("Experimental streaming pipeline failed")
                while not q.empty():
                    yield q.get_nowait()
                run_ctx.close(verified_count=0, total_pairs=len(json_rows))
                yield _format_sse("error", str(exc))
    finally:
        await _mcp.__aexit__(None, None, None)
