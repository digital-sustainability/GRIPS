"""
Streaming version of run_pipeline.

Async generator that yields SSE-formatted progress events as each pipeline
step completes. Step functions in pipeline.py carry @sse_step decorators that
push events onto a ContextVar queue; this generator drains that queue
continuously while each step runs, forwarding events to the HTTP client as
soon as they are emitted.

Sync steps (gap_analysis, generation) are dispatched to a thread-pool executor
so the event loop stays free to drain the queue during their blocking LLM calls.
Async steps are wrapped in asyncio tasks for the same reason.

Wraps all steps in a RunTracer so Phoenix still gets a proper pipeline.run
root span and all @traced child spans nest under it correctly.
"""
from __future__ import annotations

import asyncio
import contextvars
import queue
from typing import Any, AsyncGenerator

from opentelemetry import trace

from shared.schemas import (
    GapAnalysis,
    MergedRagResult,
    PipelineRequest,
    StatementPair,
    VerificationResult,
    WebSearchRawResponse,
    WebSearchSynthesisResponse,
)
from shared.run_tracer import RunTracer
from shared.run_config import set_overrides, set_analysis_id
from shared.llm_client import reset_call_count, get_token_usage
from fastmcp import Client
from config import MCP_URL
from shared.sse_context import set_sse_queue, emit_sse, _format_sse
from shared.logging_config import get_logger

logger = get_logger("pipeline_stream")
from coordinator.pipeline import (
    _retrieve_and_merge,
    _step_gap_analysis,
    _step_websearch,
    _step_extract,
    _step_verify,
    _step_generate_json,
    _mcp_client_var,
)


class _Step:
    """
    Async-iterable wrapper that runs a pipeline step while draining the SSE queue.

    Usage::

        s = _Step(some_coro(), q)
        async for event in s:
            yield event
        result = s.result

    Works with both coroutines (wrapped in a Task) and Futures returned by
    run_in_executor. After the loop exhausts, ``s.result`` holds the return
    value; any exception from the step is re-raised at that point.
    """

    def __init__(
        self,
        awaitable: asyncio.Future | asyncio.Task,
        q: queue.Queue,
    ) -> None:
        if asyncio.iscoroutine(awaitable):
            self._fut: asyncio.Future = asyncio.create_task(awaitable)
        else:
            self._fut = awaitable
        self._q = q
        self.result: Any = None

    def __aiter__(self) -> AsyncGenerator[str, None]:
        return self._drain()

    async def _drain(self) -> AsyncGenerator[str, None]:
        while not self._fut.done():
            while not self._q.empty():
                yield self._q.get_nowait()
            await asyncio.sleep(0.05)
        while not self._q.empty():
            yield self._q.get_nowait()
        self.result = self._fut.result()  # re-raises on exception


async def run_pipeline_stream(
    request: PipelineRequest,
    parent_span: trace.Span | None = None,
) -> AsyncGenerator[str, None]:
    """
    Async generator that yields SSE events as each pipeline step runs.

    Wraps all steps in a RunTracer so Phoenix receives a proper
    pipeline.run root span with all @traced children nested under it.
    """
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
            verified: list[VerificationResult] = []
            pairs: list[StatementPair] = []
            try:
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
                    async for event in s: yield event
                    merged = s.result

                    ctx = contextvars.copy_context()
                    s = _Step(loop.run_in_executor(None, lambda: ctx.run(_step_gap_analysis, merged, request.prompt)), q)
                    async for event in s: yield event
                    gap = s.result

                s = _Step(_step_websearch(gap, request.prompt), q)
                async for event in s: yield event
                web_raw, web_synth = s.result

                s = _Step(_step_extract(request.prompt, merged, web_raw, web_synth), q)
                async for event in s: yield event
                pairs, retry_count = s.result

                s = _Step(_step_verify(request.prompt, pairs, merged, retry_count), q)
                async for event in s: yield event
                verified, pairs = s.result

                ctx = contextvars.copy_context()
                s = _Step(
                    loop.run_in_executor(
                        None, lambda: ctx.run(_step_generate_json, request.prompt, verified, run_ctx=run_ctx, sector=request.sector)
                    ),
                    q,
                )
                async for event in s: yield event
                json_raw: list[Any] = s.result

                run_ctx.close(verified_count=len(verified), total_pairs=len(pairs))
                usage = get_token_usage()
                emit_sse("token_usage", "Token usage for this run", data={
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "total_tokens": usage.total,
                    "cached_tokens": usage.cached_tokens,
                    "cache_write_tokens": usage.cache_write_tokens,
                    "cost_usd": usage.cost_usd,
                })
                emit_sse("complete", "Pipeline completed successfully", data={"structured_result": json_raw})
                while not q.empty():
                    yield q.get_nowait()

            except Exception as exc:
                logger.exception("Streaming pipeline failed")
                logger.error(exc)
                while not q.empty():
                    yield q.get_nowait()
                run_ctx.close(verified_count=len(verified), total_pairs=len(pairs))
                yield _format_sse("error", str(exc))
    finally:
        await _mcp.__aexit__(None, None, None)
