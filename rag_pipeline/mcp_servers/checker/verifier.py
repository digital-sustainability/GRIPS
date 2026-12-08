"""
Checker verification routing logic — extracted for reuse in unified server.

Implements the full Verification Sub-Process from the architecture diagram:
- Web lane:  PingChecker → SemanticChecker → LLMChecker
- PDF lane:  PDFStatementChecker → LLMChecker

Each sub-step is traced as an OTel span via @traced.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[3]))

from shared.schemas import StatementPair, VerificationResult, SourceType
from shared.exceptions import LLMParsingError
from mcp_servers.checker.ping_checker import ping_url
from mcp_servers.checker.semantic_checker import check_semantic_match
from mcp_servers.checker.llm_checker import llm_check_statement
from mcp_servers.checker.pdf_checker import check_pdf_statement
from shared.logging_config import get_logger
from shared.tracing import traced

logger = get_logger("checker")


async def route_pair(pair: StatementPair) -> VerificationResult:
    """Route a statement pair to the appropriate verification lane."""
    try:
        if pair.source_type == SourceType.web:
            result = await verify_web(pair)
        else:
            result = await verify_pdf(pair)
        return result
    except LLMParsingError:
        raise
    except Exception as e:
        logger.warning(
            "Verification failed for pair %s: %s: %s",
            pair.pair_id,
            type(e).__name__,
            str(e),
        )
        return VerificationResult(
            pair_id=pair.pair_id,
            statement=pair.statement,
            source_path=pair.source_path,
            chunk_id=pair.chunk_id,
            statement_true=False,
            reason=f"Verification error: {type(e).__name__}: {str(e)}",
        )


# ── Sub-step traced helpers ──────────────────────────────────────────────────


@traced("checker.ping_check", kind="TOOL", tracer="checker", input="url")
async def _ping_step(url: str, *, __span__=None) -> bool:
    alive = await ping_url(url)
    __span__.set_attribute("ping.reachable", alive)
    return alive


@traced(
    "checker.semantic_check",
    kind="CHAIN",
    tracer="checker",
    input=lambda ba: ba["statement"][:500],
)
async def _semantic_step(url: str, statement: str, *, __span__=None) -> tuple[bool, str, float]:
    __span__.set_attribute("semantic.url", url)
    match, page_text, sim = await check_semantic_match(url, statement)
    __span__.set_attribute("semantic.similarity", sim)
    __span__.set_attribute("semantic.match", match)
    __span__.set_attribute("semantic.page_text_length", len(page_text) if page_text else 0)
    return match, page_text, sim


@traced(
    "checker.llm_check",
    kind="LLM",
    tracer="checker",
    input=lambda ba: ba["statement"][:500],
)
async def _llm_step(statement: str, source_text: str, *, __span__=None) -> tuple[bool, float, str]:
    supported, confidence, reason = await llm_check_statement(statement, source_text)
    __span__.set_attribute("llm_check.supported", supported)
    __span__.set_attribute("llm_check.confidence", confidence)
    __span__.set_attribute("llm_check.reason", reason or "")
    return supported, confidence, reason


@traced(
    "checker.pdf_semantic_check",
    kind="CHAIN",
    tracer="checker",
    input=lambda ba: ba["statement"][:500],
    output=lambda r: f"is_grounded={r[0]} text_length={len(r[1])}",
)
async def _pdf_semantic_step(
    statement: str, chunk_text: str, source_path: str, *, __span__=None
) -> tuple[bool, str]:
    __span__.set_attribute("pdf.source_path", source_path or "N/A")
    __span__.set_attribute("pdf.chunk_text_length", len(chunk_text))
    grounded, text = await check_pdf_statement(statement, chunk_text)
    __span__.set_attribute("pdf.grounded", grounded)
    return grounded, text


# ── Lane orchestration ───────────────────────────────────────────────────────


async def verify_web(pair: StatementPair) -> VerificationResult:
    """Web lane: resolve chunk_id → url, then ping → semantic → llm verification."""
    base = dict(
        pair_id=pair.pair_id,
        statement=pair.statement,
        chunk_id=pair.chunk_id,
    )

    if not pair.chunk_id:
        return VerificationResult(**base, statement_true=False, reason="Missing chunk_id for web pair")

    from mcp_servers.web_rag.indexer import get_web_chunk
    web_chunk = get_web_chunk(pair.chunk_id)
    if not web_chunk:
        return VerificationResult(
            **base, statement_true=False, reason=f"Web chunk {pair.chunk_id!r} not found in index"
        )

    url = web_chunk["url"]
    base["url"] = url  # include resolved url in result for display

    if not url:
        return VerificationResult(**base, statement_true=False, reason="Web chunk has no URL")

    # Step 1 — PingChecker
    alive = await _ping_step(url)
    if not alive:
        return VerificationResult(
            **base, statement_true=False, reason="URL unreachable (dead link)"
        )

    # Step 2 — SemanticChecker
    match, page_text, sim = await _semantic_step(url, pair.statement)
    if not match:
        return VerificationResult(
            **base,
            statement_true=False,
            reason="Page content does not semantically match the statement",
        )

    # Step 3 — LLMChecker
    supported, confidence, reason = await _llm_step(pair.statement, page_text)

    reason = reason if reason != "" else "LLM: statement not explicitly supported by source"

    if not supported:
        return VerificationResult(**base, statement_true=False, reason=reason)

    return VerificationResult(**base, statement_true=True, confidence=confidence)


async def verify_pdf(pair: StatementPair) -> VerificationResult:
    """PDF lane: pdf_checker → llm verification."""
    base = dict(
        pair_id=pair.pair_id,
        statement=pair.statement,
        source_path=pair.source_path,
        chunk_id=pair.chunk_id,
    )
    chunk_text = pair.chunk_text or ""

    # Step 1 — PDF Statement Checker (semantic grounding)
    grounded, text = await _pdf_semantic_step(
        pair.statement, chunk_text, pair.source_path or "N/A"
    )
    if not grounded:
        return VerificationResult(
            **base,
            statement_true=False,
            reason="Statement not semantically grounded in the PDF chunk",
        )

    # Step 2 — LLMChecker
    supported, confidence, reason = await _llm_step(pair.statement, text)

    reason = reason if reason != "" else "LLM: statement not explicitly supported by PDF chunk"
    if not supported:
        return VerificationResult(**base, statement_true=False, reason=reason)

    return VerificationResult(**base, statement_true=True, confidence=confidence)
