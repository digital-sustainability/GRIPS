import asyncio
import json
from typing import Any
from shared.schemas import EvaluationRequest, TableSimilarityResult
from shared.llm_client import complete_async
from shared.nlp_utils import parse_llm_json, strip_chunk_refs
from shared.logging_config import get_logger
from coordinator.row_verifier import fetch_chunks_by_ids
from coordinator.table_similarity import evaluate_table_similarity
from config import LLM_CHECKER_MAX_CHARS

logger = get_logger("evaluation")


def _strip_chunk_refs(row: dict) -> dict:
    cleaned = strip_chunk_refs(row)
    for k, v in cleaned.items():
        if isinstance(v, str) and "Chunk" in v:
            logger.warning("Chunk reference not fully stripped from field %r: %r", k, v)
    return cleaned


def _build_sources_block(chunk_ids: list[str], chunk_texts: dict[str, str]) -> str:
    """Render the source chunks for a single row as a numbered block.

    Truncates each chunk text to LLM_CHECKER_MAX_CHARS to bound prompt size.
    Returns a sentinel string if no chunk_ids or none could be resolved.
    """
    if not chunk_ids:
        return "[Keine Quell-Chunks verfügbar — Faktenbasiertheit kann nicht beurteilt werden.]"

    parts: list[str] = []
    resolved = 0
    for i, cid in enumerate(chunk_ids, start=1):
        text = chunk_texts.get(cid)
        if not text:
            parts.append(f"[{i}] chunk_id={cid}\n[Chunk-Text nicht auffindbar]")
            continue
        parts.append(f"[{i}] chunk_id={cid}\n{text}")
        resolved += 1

    if resolved == 0:
        return "[Keine Quell-Chunks verfügbar — Faktenbasiertheit kann nicht beurteilt werden.]"

    return "\n\n".join(parts)


_PROMPT = """Du bist ein strenger Qualitätsprüfer für automatisch generierte Ausschreibungskriterien im Bereich nachhaltige öffentliche Beschaffung in der Schweiz. Deine Aufgabe ist eine kritische, ungeschönte Beurteilung.

**WICHTIG**: Befolge das Antwortformat EXAKT wie unten angegeben.

**Bewertungsskala** (verbindlich):
- 1 = Ungenügend: Schwerwiegende Mängel, nicht verwendbar ohne grundlegende Überarbeitung
- 2 = Mangelhaft: Erhebliche Schwächen, die den praktischen Einsatz stark einschränken
- 3 = Ausreichend: Grundanforderungen teilweise erfüllt, aber wesentliche Lücken vorhanden
- 4 = Gut: Solide Qualität mit kleineren Verbesserungsmöglichkeiten
- 5 = Ausgezeichnet: Professionell, vollständig und direkt einsetzbar

**Kalibrierungsregel**: Wenn deine Begründung einen wesentlichen Mangel beschreibt (fehlende Nachweise, unklare Anforderungen, vage Formulierungen), MUSS der Score ≤ 2 sein. Ein Score von 3 oder höher ist nur gerechtfertigt, wenn das Kriterium trotz kleinerer Schwächen grundsätzlich funktioniert. Vermeide Tendenz zur Mitte – nutze die volle Skala.

**Bewertungsaspekte**:

1. Fachliche Korrektheit und Relevanz: Entspricht der Inhalt dem aktuellen Stand des Wissens über nachhaltige öffentliche Beschaffung in der Schweiz? Ist das Thema relevant für den Sektor?
2. Vollständigkeit der Beschreibung: Beantwortet das Kriterium die Fragen: Was wird gefordert? Warum ist das relevant? Wie kann es nachgewiesen werden? Besteht das Ausschreibungskriterium aus mindestens drei fachlich klaren, zusammenhängenden Sätzen?
3. Nachweisbarkeit und Überprüfbarkeit: Ist klar definiert, wie die Erfüllung des Kriteriums nachgewiesen werden kann? Werden konkrete Belege, Zertifikate, Berichte oder Selbstdeklarationen genannt? Ist das Kriterium so formuliert, dass Angebote objektiv und vergleichbar bewertet werden können?
4. Sprachliche und formale Qualität: Ist die Formulierung professionell, formal korrekt und geeignet für offizielle Ausschreibungsdokumente? Werden unnötige Floskeln vermieden und Fachbegriffe korrekt verwendet?
5. Faktenbasiertheit (Grounding gegenüber Quell-Chunks): Lassen sich die wesentlichen Aussagen, Anforderungen und Schwellenwerte des Kriteriums konkret in den unten beigefügten QUELL-CHUNKS nachweisen? Paraphrasen und sinngemässe Übernahmen zählen als gestützt. Allgemeines Beschaffungsvokabular (Gesetzesnamen, Standardbegriffe) muss nicht belegt sein. Substantielle Behauptungen, die in keinem Chunk vorkommen, führen zu einem niedrigen Score. Bewerte konservativ — im Zweifel niedriger. Wenn keine Quell-Chunks vorliegen (Hinweistext anstelle von Chunks), setze score auf null und erkläre dies in der Begründung.

**AUFGABE**: Bewerte auf einer Skala von 1 (ungenügend) bis 5 (ausgezeichnet) für jede Dimension. Sei streng – eine 5 ist selten, eine 1 oder 2 ist bei echten Mängeln zwingend.

**ANTWORTFORMAT** (EXAKT befolgen). Gib nur das JSON zurück, keine Prosa, keine Erklärungen außerhalb des JSON. Fülle die Begründungen mit 1-3 Sätzen aus, um deine Bewertung zu erläutern. Optional kannst du am Ende einen Verbesserungsvorschlag hinzufügen.


  {
    "handlungsfeld_id": "[ID aus der Tabelle]",
    "kriterium_id": "[ID aus der Tabelle]",
    "bewertungen": {
      "fachliche_korrektheit_relevanz": {
        "score": 1,
        "begruendung": "[1-3 Sätze]"
      },
      "vollstaendigkeit_beschreibung": {
        "score": 1,
        "begruendung": "[1-3 Sätze]"
      },
      "nachweisbarkeit_ueberpruefbarkeit": {
        "score": 1,
        "begruendung": "[1-3 Sätze]"
      },
      "sprachliche_formale_qualitaet": {
        "score": 1,
        "begruendung": "[1-3 Sätze]"
      },
      "faktenbasiertheit": {
        "score": 1,
        "begruendung": "[1-3 Sätze, oder Hinweis falls keine Chunks vorliegen]"
      }
    },
    "verbesserungsvorschlag": "[Optional]"
  }

Beurteile bitte den folgenden Eintrag. Die zugehörigen Quell-Chunks sind am Ende angefügt und dienen ausschliesslich der Bewertung der Dimension "faktenbasiertheit".

"""


async def run_evaluation(
    evaluation_request: EvaluationRequest,
) -> dict[str, Any]:
    """Score each generated criteria row on five quality dimensions (1–5 scale)
    and assess the table as a whole on a 1–5 diversity scale.

    The fifth row-level dimension, "faktenbasiertheit", measures grounding
    against the row's source chunks (looked up by chunk_id in OpenSearch).
    The table-level "diversitaetsscore" runs as a single concurrent LLM call.

    Args:
        evaluation_request: Contains the model override and the list of rows to score.

    Returns:
        ``{"rows": list aligned with input rows (None where both attempts failed),
           "table_similarity": TableSimilarityResult | None}``.
    """
    from config import EVALUATION_MODEL, EVALUATION_CONCURRENCY
    model = evaluation_request.model or EVALUATION_MODEL
    rows = evaluation_request.rows

    all_chunk_ids: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for cid in row.get("chunkIds", []) or []:
            if cid and cid not in seen:
                seen.add(cid)
                all_chunk_ids.append(cid)

    chunk_texts: dict[str, str] = {}
    if all_chunk_ids:
        try:
            chunk_texts = fetch_chunks_by_ids(all_chunk_ids)
            logger.info(
                "Fetched %d/%d source chunks for evaluation grounding",
                len(chunk_texts), len(all_chunk_ids),
            )
        except Exception:
            logger.warning("Failed to fetch source chunks; grounding dimension will be null", exc_info=True)
    else:
        logger.info("No chunk_ids on incoming rows; grounding dimension will be null for all rows")

    semaphore = asyncio.Semaphore(max(EVALUATION_CONCURRENCY, 1))

    async def _evaluate_row(index: int, row: dict) -> tuple[int, dict | None, bool]:
        async with semaphore:
            try:
                row_chunk_ids = [cid for cid in (row.get("chunkIds") or []) if cid]
                sources_block = _build_sources_block(row_chunk_ids, chunk_texts)
                cleaned_row = _strip_chunk_refs(row)
                user_message = (
                    _PROMPT
                    + json.dumps(cleaned_row, ensure_ascii=False, indent=2)
                    + "\n\n=== QUELL-CHUNKS ===\n"
                    + sources_block
                )
                raw = await complete_async(
                    model,
                    messages=[{"role": "user", "content": user_message}]
                )
                return index, parse_llm_json(raw, caller="evaluation"), False
            except Exception:
                logger.warning("Evaluation failed for row %d, will retry", index, exc_info=True)
                return index, None, True  # should_retry

    results: list[dict | None] = [None] * len(rows)
    retry_queue: list[tuple[int, dict]] = []

    table_similarity_task = asyncio.create_task(evaluate_table_similarity(rows, model))

    tasks = [asyncio.create_task(_evaluate_row(i, row)) for i, row in enumerate(rows)]
    for task in asyncio.as_completed(tasks):
        index, result, should_retry = await task
        if should_retry:
            retry_queue.append((index, rows[index]))
        else:
            results[index] = result

    if retry_queue:
        logger.warning("Retrying evaluation for %d rows", len(retry_queue))
        retry_tasks = [asyncio.create_task(_evaluate_row(i, row)) for i, row in retry_queue]
        for task in asyncio.as_completed(retry_tasks):
            index, result, should_retry = await task
            if result is not None:
                results[index] = result

    table_similarity: TableSimilarityResult | None
    try:
        table_similarity = await table_similarity_task
    except Exception:
        logger.warning("Table similarity evaluation raised; returning None", exc_info=True)
        table_similarity = None

    logger.info(
        "Finished evaluation for %d rows (table diversity score: %s)",
        len(rows),
        table_similarity.diversitaetsscore if table_similarity else "n/a",
    )
    return {
        "rows": results,
        "table_similarity": table_similarity.model_dump() if table_similarity else None,
    }
