"""
Statement extractor — uses Claude to turn merged retrieval context into
verified statement–source pairs ready for the Checker MCP.

The system prompt is strict: Claude must only produce claims that are
traceable to a named source in the context, and must output valid JSON.
"""

from __future__ import annotations
import sys
from pathlib import Path

from openinference.semconv.trace import SpanAttributes

sys.path.insert(0, str(Path(__file__).parents[2]))

from config import COORDINATOR_MODEL, MAX_STATEMENT_PAIRS
from shared.run_config import resolve
from shared.llm_client import complete
from shared.schemas import (
    RagChunk,
    StatementPair,
    SourceType,
    WebSearchRawResponse,
    WebSearchSynthesisResponse,
)
from shared.logging_config import get_logger
from shared.exceptions import LLMParsingError
from shared.tracing import traced
from shared.sse_decorator import sse_step
from shared.nlp_utils import parse_llm_json
from shared.sse_context import emit_sse

logger = get_logger("statement-extractor")

_SYSTEM_PROMPT_TEMPLATE = """Du bist ein Extraktionssystem für Beschaffungsdaten. Gegeben eine Benutzeranfrage und aus
mehreren Quellen abgerufenen Kontext, extrahiere sachliche Aussagen, die die Anfrage direkt beantworten. Dein sachlicher Kontext dient als Grundlage zur Herleitung von Handlungsfeldern sowie die entsprechenden Zuschlagskriterien. Du bist ein Experte für öffentliche Beschaffung in der Schweiz und erstellst den Kontext für die Erstellung von Nachaltigkeitskriterien.

Der Text soll:
- den inhaltlichen Zusammenhang des Kriteriums beschreiben,
- seine Relevanz für nachhaltige öffentliche Beschaffung erläutern,
- sowie mögliche Nachweismethoden oder Belege vorschlagen.


Regeln:
- Extrahiere nur Aussagen, die EXPLIZIT im bereitgestellten Kontext vorhanden sind.
- Identifiziere für jede Aussage die beste einzelne Quelle, die sie stützt.
- Weise source_type als "web", "pdf" oder "internal" zu.
- Füge für ALLE Quellen das chunk_id-Feld hinzu (kopiere den chunk_id-Wert aus dem [SOURCE chunk_id=...]-Tag exakt).
- Erfinde nichts, schlussfolgere nicht und paraphrasiere nicht über den Kontext hinaus.
- Extrahiere maximal {max_statement_pairs} Aussagen. Fokussiere auf Qualität und Relevanz, nicht Quantität.
- Gib nur ein JSON-Array zurück — keine Prosa, keine Markdown-Fences.
- Wo sinnvoll, **verwende oder paraphrasiere Formulierungen aus den offiziellen Kriterien**, insbesondere zur Beschreibung nachhaltiger Praktiken und Nachweismethoden. Ziel ist eine möglichst realitätsnahe und fachlich fundierte Darstellung.

Output format:
[
  {{
    "statement": "...",
    "source_type": "web|pdf|internal",
    "chunk_id": "..."
  }}
]
"""


def extract_statement_pairs(
    prompt: str,
    chunks: list[RagChunk],
    web_raw: WebSearchRawResponse | None = None,
    web_synthesis: WebSearchSynthesisResponse | None = None,
) -> list[StatementPair]:
    """Extract verifiable statement-source pairs from RAG chunks and web results.

    Calls the LLM to identify factual claims, then runs a deterministic
    backfill pass to match each claim's chunk_id back to the original chunk text.

    Args:
        prompt: The sector/topic prompt driving claim relevance.
        chunks: Merged RAG chunks from OpenSearch retrieval.
        web_raw: Optional raw Tavily results to include as additional sources.
        web_synthesis: Optional synthesised web answer (used as supplementary context).

    Returns:
        List of StatementPair objects, each carrying a statement, source type,
        chunk_id, and resolved chunk_text.
    """
    system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(
        max_statement_pairs=resolve("max_statement_pairs", MAX_STATEMENT_PAIRS)
    )

    context_parts: list[str] = []

    for chunk in chunks:
        src = chunk.source_path or f"source:{chunk.source_type.value}"
        context_parts.append(
            f"[SOURCE type={chunk.source_type.value} path={src} chunk_id={chunk.chunk_id}]\n{chunk.chunk}"
        )

    if web_raw:
        for r in web_raw.results:
            context_parts.append(
                f"[SOURCE type=web chunk_id={r.chunk_id} url={r.url} title={r.title!r}]\n{r.content}"
            )

    if web_synthesis and web_synthesis.chunk_id:
        context_parts.append(
            f"[SOURCE type=web chunk_id={web_synthesis.chunk_id}]\n{web_synthesis.answer}"
        )

    if not context_parts:
        return []

    context = "\n\n".join(context_parts)
    user_msg = f"Query: {prompt}\n\nContext:\n{context}"
    logger.info("user msg sent to statement extractor has length: %d chars", len(user_msg))

    raw_text = ""
    try:
        emit_sse(
            "progress",
            f"Calling LLM for statement extraction ({len(chunks)} chunks, {len(user_msg)} chars)…",
            step="extraction",
        )
        raw_text = complete(
            resolve("coordinator_model", COORDINATOR_MODEL),
            system=system_prompt,
            messages=[{"role": "user", "content": user_msg}],
            max_tokens=16000,
        ).strip()
        emit_sse("progress", f"LLM responded — parsing statement pairs…", step="extraction")

        items = parse_llm_json(raw_text, caller="statement extractor", unwrap_array=True)

        if items == []:
            logger.error("LLM returned an empty array — no statement pairs extracted.")
            raise LLMParsingError("LLM returned an empty array — no statement pairs extracted.")

        pairs = []
        for item in items:
            pairs.append(
                StatementPair(
                    statement=item["statement"],
                    source_type=SourceType(item["source_type"]),
                    chunk_id=item.get("chunk_id"),
                )
            )

        if not pairs:
            logger.warning(
                "LLM returned 0 statement pairs. Raw response (%d chars): %s",
                len(raw_text),
                raw_text[:500],
            )
            return pairs

        _resolve_chunk_references(pairs, chunks)
        return pairs

    except (KeyError, ValueError) as e:
        logger.error(
            "Statement extraction failed: schema mismatch — %s. Response: %s",
            str(e),
            raw_text[:300],
        )
        raise LLMParsingError(f"LLM response schema invalid: {str(e)}") from e


@sse_step(
    "extraction",
    before=lambda ba: f"Resolving chunk references for {len(ba['pairs'])} pairs…",
    after=lambda _: "Chunk references resolved",
)
@traced(
    "statement_extractor.resolve_chunk_references",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: f"{len(ba['pairs'])} pairs, {len(ba['chunks'])} chunks",
)
def _resolve_chunk_references(pairs: list[StatementPair], chunks: list[RagChunk], *, __span__=None) -> None:
    """Populate chunk_text (and source_path for pdf/internal) on all pairs via chunk_id lookup.

    - pdf/internal: resolved from the in-memory chunk list returned by RAG retrieval
    - web: resolved from the web_rag OpenSearch index (chunk_text = Tavily content)
    """
    from mcp_servers.web_rag.indexer import get_web_chunk

    chunk_map: dict[str, RagChunk] = {c.chunk_id: c for c in chunks if c.chunk_id}

    resolved = 0
    unresolved = 0
    for pair in pairs:
        if not pair.chunk_id:
            unresolved += 1
            continue

        if pair.source_type == SourceType.web:
            web_chunk = get_web_chunk(pair.chunk_id)
            if web_chunk:
                pair.chunk_text = web_chunk["content"]
                resolved += 1
            else:
                logger.warning("No web chunk found for chunk_id=%s", pair.chunk_id)
                unresolved += 1
        else:
            chunk = chunk_map.get(pair.chunk_id)
            if chunk is not None:
                pair.chunk_text = chunk.chunk
                pair.source_path = chunk.source_path
                resolved += 1
            else:
                logger.warning(
                    "No chunk found for chunk_id=%s — pair will have no chunk_text",
                    pair.chunk_id,
                )
                unresolved += 1

    __span__.set_attribute(SpanAttributes.OUTPUT_VALUE, f"resolved={resolved}, unresolved={unresolved}")
    emit_sse("progress", f"Resolved chunk references: {resolved} resolved, {unresolved} unresolved.", step="extraction")

