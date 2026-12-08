"""
Chain-of-Thought Top-Down generator.

Like the experimental generator (single LLM call, raw RAG chunks, same JSON schema)
but the system prompt explicitly instructs the model to reason top-down:
  Step 1 — identify Handlungsfelder
  Step 2 — derive Kriterien per Handlungsfeld
  Step 3 — define Ambitionsniveaus per Kriterium

The model reasons through the steps internally and outputs only the JSON array.
"""

from __future__ import annotations

import json
from pathlib import Path

from config import COORDINATOR_MODEL, MAX_STATEMENT_PAIRS
from shared.run_config import resolve
from shared.llm_client import complete
from shared.schemas import RagChunk, WebSearchRawResponse
from shared.logging_config import get_logger
from shared.nlp_utils import parse_llm_json
from shared.exceptions import LLMParsingError
from shared.sse_context import emit_sse
from coordinator.generation.generator import _SYSTEM_PROMPT
from coordinator.generation.generator_base import BaseGenerator as _BaseGenerator, GeneratorInput
from coordinator.generation.generator_experimental import (
    _build_user_message,
    _inject_sources_from_chunks,
    _filter_unsourced_rows_exp,
)

logger = get_logger("generator-cot-topdown")

_COT_PREAMBLE = """
Gehe bei der Erstellung des JSON-Arrays gedanklich in drei Schritten vor:

Schritt 1 – Welche Handlungsfelder sind für diesen Sektor und die vorliegenden Fakten relevant?
Schritt 2 – Welche konkreten Ausschreibungskriterien gehören zu jedem Handlungsfeld? Leite sie aus den FAKT-Referenzen ab.
Schritt 3 – Welche Ambitionsniveaus (Basis, Gute Praxis, Vorbild) passen zu jedem Kriterium? Prüfe, ob quantitative Abstufungen möglich sind.

Gib **ausschliesslich** das JSON-Array aus – keinen weiteren Text.
"""

_COT_SYSTEM_PROMPT = _SYSTEM_PROMPT.rstrip() + "\n" + _COT_PREAMBLE


def generate_json_cot_topdown(
    prompt: str,
    chunks: list[RagChunk],
    web_raw: WebSearchRawResponse | None = None,
    run_dir: Path | None = None,
    sector: str | None = None,
) -> str:
    max_rows = resolve("max_statement_pairs", MAX_STATEMENT_PAIRS)
    user_msg = _build_user_message(prompt, chunks, web_raw, max_rows=max_rows, sector=sector)
    total_facts = len(chunks) + (len(web_raw.results) if web_raw else 0)

    logger.info(
        "CoT top-down generator input: %d RAG chunks + %d web results, %d chars",
        len(chunks),
        len(web_raw.results) if web_raw else 0,
        len(user_msg),
    )

    if run_dir is not None:
        prompt_file = run_dir / "generator_cot_topdown_prompt.txt"
        prompt_file.write_text(
            f"=== SYSTEM ===\n{_COT_SYSTEM_PROMPT}\n\n=== USER ===\n{user_msg}",
            encoding="utf-8",
        )

    emit_sse(
        "progress",
        f"Calling LLM for CoT top-down criteria generation ({total_facts} chunks)…",
        step="generation",
    )
    raw_text = complete(
        resolve("coordinator_model", COORDINATOR_MODEL),
        system=_COT_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
        max_tokens=None,
    )
    emit_sse("progress", "LLM responded — parsing JSON…", step="generation")

    if not raw_text:
        raise LLMParsingError("LLM returned empty response in CoT top-down generator")

    rows = parse_llm_json(raw_text.strip(), caller="cot_topdown generator", unwrap_array=True)
    rows = _inject_sources_from_chunks(rows, chunks, web_raw)
    rows = _filter_unsourced_rows_exp(rows)
    return json.dumps(rows, ensure_ascii=False)


class CotTopDownGenerator(_BaseGenerator):
    """Single-call CoT generator that reasons top-down (HF → Kriterien → Ambitionsniveaus)."""

    def generate(self, inp: GeneratorInput) -> str:
        if not isinstance(inp, GeneratorInput):
            raise TypeError(f"Expected GeneratorInput, got {type(inp)}")
        if inp.chunks is None:
            raise ValueError(
                "CotTopDownGenerator requires chunks but got None. "
                "Use 'standard' strategy for verified-pair-based generation."
            )
        return generate_json_cot_topdown(inp.prompt, inp.chunks, inp.web_raw, inp.run_dir, inp.sector)
