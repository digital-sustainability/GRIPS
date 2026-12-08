"""
Experimental generator — like generator.py but takes raw RagChunk + web results
instead of a list[VerificationResult].

The same _SYSTEM_PROMPT is reused. The user message is assembled from raw chunks
numbered as [FAKT N], so the LLM can still emit fact_ids in its output and
_inject_sources_from_chunks maps those back to real chunk_ids and quelle values.
"""

from __future__ import annotations

import json
from pathlib import Path

from config import COORDINATOR_MODEL, MAX_STATEMENT_PAIRS
from shared.run_config import resolve
from shared.llm_client import complete
from shared.schemas import RagChunk, WebSearchRawResponse
from shared.logging_config import get_logger
from shared.tracing import traced
from shared.sse_decorator import sse_step
from shared.nlp_utils import parse_llm_json, scrub_fakt_refs
from shared.exceptions import LLMParsingError
from shared.sse_context import emit_sse
from coordinator.generation.generator import _SYSTEM_PROMPT  # reuse verbatim
from coordinator.generation.generator_base import BaseGenerator as _BaseGenerator

logger = get_logger("generator-experimental")


def generate_json_from_chunks(
    prompt: str,
    chunks: list[RagChunk],
    web_raw: WebSearchRawResponse | None = None,
    run_dir: Path | None = None,
    sector: str | None = None,
) -> str:
    """Generate structured JSON from raw RAG chunks (no verified pairs needed).


    Args:
        prompt:  The original user query / sector label.
        chunks:  Raw RAG chunks from retrieval (will be capped).
        web_raw: Optional web search results to include alongside RAG chunks.
        run_dir: If provided, the LLM prompt is persisted as generator_exp_prompt.txt.

    Returns:
        JSON string with chunk_ids injected and rows without any chunk reference removed.

    Raises:
        LLMParsingError: If the LLM response is empty or cannot be parsed.
    """
    capped_chunks = chunks
    max_rows = resolve("max_statement_pairs", MAX_STATEMENT_PAIRS)
    user_msg = _build_user_message(prompt, capped_chunks, web_raw, max_rows=max_rows, sector=sector)
    total_facts = len(capped_chunks) + (len(web_raw.results) if web_raw else 0)

    logger.info(
        "Experimental generator input: %d RAG chunks + %d web results, %d chars",
        len(capped_chunks),
        len(web_raw.results) if web_raw else 0,
        len(user_msg),
    )

    if run_dir is not None:
        prompt_file = run_dir / "generator_exp_prompt.txt"
        prompt_file.write_text(
            f"=== SYSTEM ===\n{_SYSTEM_PROMPT}\n\n=== USER ===\n{user_msg}",
            encoding="utf-8",
        )


    emit_sse(
        "progress",
        f"Calling LLM for criteria generation ({total_facts} chunks + web results)…",
        step="generation",
    )
    raw_text = complete(
        resolve("coordinator_model", COORDINATOR_MODEL),
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
        max_tokens=None,
    )
    emit_sse("progress", "LLM responded — parsing generated JSON…", step="generation")

    if not raw_text:
        raise LLMParsingError("LLM returned empty response in experimental generator")
    rows = parse_llm_json(raw_text.strip(), caller="experimental generator", unwrap_array=True)
    rows = _inject_sources_from_chunks(rows, capped_chunks, web_raw)
    rows = _filter_unsourced_rows_exp(rows)
    return json.dumps(rows, ensure_ascii=False)


class ExperimentalGenerator(_BaseGenerator):
    """Strategy that generates criteria directly from raw RAG chunks."""

    def generate(self, inp) -> str:
        """Generate procurement criteria JSON directly from raw RAG chunks.

        Args:
            inp: GeneratorInput with ``chunks`` populated.

        Returns:
            JSON string of generated criteria rows.

        Raises:
            ValueError: If ``inp.chunks`` is None.
        """
        from coordinator.generation.generator_base import GeneratorInput
        if not isinstance(inp, GeneratorInput):
            raise TypeError(f"Expected GeneratorInput, got {type(inp)}")
        if inp.chunks is None:
            raise ValueError(
                "ExperimentalGenerator requires chunks but got None. "
                "Use 'standard' strategy for verified-pair-based generation."
            )
        return generate_json_from_chunks(inp.prompt, inp.chunks, inp.web_raw, inp.run_dir, inp.sector)


def _build_user_message(
    prompt: str,
    chunks: list[RagChunk],
    web_raw: WebSearchRawResponse | None,
    max_rows: int = MAX_STATEMENT_PAIRS,
    sector: str | None = None,
) -> str:
    """Assemble user message from raw chunks and optional web results.

    Each input is numbered as [FAKT N] so the LLM can reference them via fact_ids.
    RAG chunks come first, then web results.
    """
    parts: list[str] = []
    fact_index = 1

    for chunk in chunks:
        cid = chunk.chunk_id or "?"
        parts.append(
            f"[FAKT {fact_index}] (Chunk-ID: {cid})\n{chunk.chunk}"
        )
        fact_index += 1

    if web_raw:
        for result in web_raw.results:
            cid = result.chunk_id or "?"
            parts.append(
                f"[FAKT {fact_index}] (Chunk-ID: {cid})\n{result.content}"
            )
            fact_index += 1

    sections = [
        f"Sektor: {sector}",
        f"Generiere ungefähr {max_rows} Kriterien (Einträge im JSON-Array). Wenn möglich versuche mindestens zwei Kriterien pro Handlungsfeld zu generieren.",
    ]

    if parts:
        sections.append("Wissenskontext:\n" + "\n\n".join(parts))
    return "\n\n".join(sections)


@sse_step(
    "generation",
    before=lambda ba: f"Injecting sources into {len(ba['rows'])} rows…",
    after=lambda r: f"Source injection complete — {len(r)} rows",
)
@traced(
    "generator_exp.inject_sources",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: f"{len(ba['rows'])} rows, {len(ba['chunks'])} chunks",
    output=lambda r: f"{len(r)} rows",
)
def _inject_sources_from_chunks(
    rows: list[dict],
    chunks: list[RagChunk],
    web_raw: WebSearchRawResponse | None,
    *,
    __span__=None,
) -> list[dict]:
    """Map fact_ids back to real quelle + chunk_ids from the raw chunk list.

    The LLM emits ``fact_ids: [1, 3]``. We index into the combined
    [chunks + web_raw.results] list (1-based) and extract source + chunk_id.
    """
    # Build a flat ordered list of (source, chunk_id) matching FAKT numbering
    fact_sources: list[tuple[str, str]] = []
    for chunk in chunks:
        source = chunk.source_path or ""
        cid = chunk.chunk_id or ""
        fact_sources.append((source, cid))
    if web_raw:
        for result in web_raw.results:
            fact_sources.append((result.url or "", result.chunk_id or ""))

    fact_map: dict[int, str] = {
        i: cid for i, (_, cid) in enumerate(fact_sources, 1) if cid
    }
    resolved = 0
    unresolved = 0
    for row in rows:
        fact_ids = row.pop("fact_ids", None) or []
        sources: list[str] = []
        chunk_ids: list[str] = []
        for fid in fact_ids:
            try:
                idx = int(fid) - 1
            except (TypeError, ValueError):
                continue
            if 0 <= idx < len(fact_sources):
                src, cid = fact_sources[idx]
                if src and src not in sources:
                    sources.append(src)
                if cid and cid not in chunk_ids:
                    chunk_ids.append(cid)

        if sources:
            row["quelle"] = " | ".join(sources)
            resolved += 1
        else:
            logger.warning("No sources resolved for row kriteriumId=%s", row.get("kriteriumId", "?"))
            row["quelle"] = ""
            unresolved += 1
        row["chunk_ids"] = chunk_ids
        scrub_fakt_refs(row, fact_map)

    if __span__:
        __span__.set_attribute("inject.rows_resolved", resolved)
        __span__.set_attribute("inject.rows_unresolved", unresolved)
    return rows


@sse_step(
    "generation",
    before=lambda ba: f"Filtering {len(ba['rows'])} rows without any chunk reference…",
    after=lambda r: f"{len(r)} rows passed source filter",
)
@traced(
    "generator_exp.filter_unsourced",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: f"{len(ba['rows'])} rows",
    output=lambda r: f"{len(r)} rows",
)
def _filter_unsourced_rows_exp(rows: list[dict], *, __span__=None) -> list[dict]:
    """Remove rows with no quelle at all (truly unsourced)."""
    filtered = [r for r in rows if r.get("quelle")]
    discarded = len(rows) - len(filtered)
    if discarded:
        logger.info("Discarded %d rows with empty quelle", discarded)
    if __span__:
        __span__.set_attribute("filter.rows_in", len(rows))
        __span__.set_attribute("filter.rows_passed", len(filtered))
    return filtered
