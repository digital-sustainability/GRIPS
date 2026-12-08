"""
Post-generation row verifier for the experimental pipeline.

For each generated Zuschlagskriterium row, fetches its source chunks from
OpenSearch (by chunk_id) and asks the checker model whether the row's content
is grounded in those chunks. Runs verifications in parallel with a semaphore.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from config import CHECKER_MODEL, ROW_VERIFY_CONCURRENCY, LLM_CHECKER_MAX_CHARS
from config import OPENSEARCH_PDF_INDEX, OPENSEARCH_WEB_INDEX
from shared.llm_client import complete_async
from shared.run_config import resolve
from shared.nlp_utils import parse_llm_json
from shared.opensearch_utils import get_client
from shared.schemas import RowVerificationResult
from shared.logging_config import get_logger
from shared.sse_context import emit_sse

logger = get_logger("row-verifier")

_SYSTEM_PROMPT = """Du bist ein strikter Faktenprüfer für öffentliche Beschaffungskriterien.

Deine Aufgabe: Prüfe, ob der Inhalt eines generierten Zuschlagskriteriums (Kriterium, Kategorie Kriterium, Handlungsfeld und Ausschreibungskriterium) durch die bereitgestellten Quell-Chunks inhaltlich gestützt wird. Die Ambitionsniveaus (Basis, Gute Praxis, Vorbild) sind NICHT Teil der Prüfung — ignoriere sie.

Regeln:
- "Gestützt" bedeutet: Die wesentlichen Fakten, Anforderungen oder Schwellenwerte im Kriterium lassen sich auf konkrete Aussagen in den Quell-Chunks zurückführen.
- Paraphrasierungen und sinngemässe Übernahmen zählen als gestützt.
- Allgemeinwissen über Beschaffungsrecht (z.B. Gesetzesnamen, Standardbegriffe) muss nicht durch Chunks belegt sein.
- Wenn das Kriterium substantielle Behauptungen enthält, die in keinem Chunk vorkommen, gilt es als NICHT gestützt.
- Bewerte konservativ: Im Zweifel "nicht gestützt".

Antworte NUR mit gültigem JSON:
{"grounded": true|false, "confidence": 0.0-1.0, "reason": "Erklärung in 1-2 Sätzen"}"""


def fetch_chunks_by_ids(chunk_ids: list[str]) -> dict[str, str]:
    """Batch-fetch chunk texts from all three OpenSearch indices by chunk_id.

    Returns a dict mapping chunk_id -> text content.
    Makes at most 3 queries regardless of how many chunk_ids are requested.
    """
    if not chunk_ids:
        return {}

    client = get_client()
    result: dict[str, str] = {}

    index_text_field = {
        OPENSEARCH_PDF_INDEX: "text",
        OPENSEARCH_WEB_INDEX: "content",
    }

    for index, text_field in index_text_field.items():
        try:
            resp = client.search(
                index=index,
                body={
                    "query": {"terms": {"chunk_id": chunk_ids}},
                    "_source": {"includes": ["chunk_id", text_field]},
                    "size": len(chunk_ids),
                },
            )
            for hit in resp["hits"]["hits"]:
                src = hit["_source"]
                cid = src.get("chunk_id")
                text = src.get(text_field, "")
                if cid and text:
                    result[cid] = text
        except Exception as exc:
            logger.warning("chunk lookup failed for index '%s': %s", index, exc)

    return result


async def verify_rows(
    rows: list[dict[str, Any]],
) -> list[RowVerificationResult]:
    """Verify each generated row against its source chunks.

    Batch-fetches all chunk texts first, then runs LLM verification in parallel.
    """
    all_chunk_ids: list[str] = []
    for row in rows:
        for cid in row.get("chunk_ids", []):
            if cid and cid not in all_chunk_ids:
                all_chunk_ids.append(cid)

    emit_sse(
        "progress",
        f"Fetching source chunks for {len(all_chunk_ids)} unique chunk_ids…",
        step="row_verification",
    )
    chunk_texts = fetch_chunks_by_ids(all_chunk_ids)
    logger.info("Fetched %d/%d chunks from OpenSearch", len(chunk_texts), len(all_chunk_ids))

    semaphore = asyncio.Semaphore(max(ROW_VERIFY_CONCURRENCY, 1))

    async def _verify_one(index: int, row: dict) -> tuple[int, RowVerificationResult | None, bool]:
        async with semaphore:
            kriterium_id = str(row.get("kriteriumId", f"row_{index}"))
            handlungsfeld_id = str(row.get("handlungsfeldId", "?"))
            row_chunk_ids: list[str] = row.get("chunk_ids", [])

            found_ids = [cid for cid in row_chunk_ids if cid in chunk_texts]
            missing_ids = [cid for cid in row_chunk_ids if cid not in chunk_texts]

            if not found_ids:
                logger.warning(
                    "Row kriteriumId=%s has no resolvable chunks — marking ungrounded",
                    kriterium_id,
                )
                return index, RowVerificationResult(
                    kriterium_id=kriterium_id,
                    handlungsfeld_id=handlungsfeld_id,
                    grounded=False,
                    reason="Keine Quell-Chunks gefunden für diese Zeile.",
                    chunk_ids_checked=[],
                    chunk_ids_missing=missing_ids,
                ), False

            chunks_section = "\n\n".join(
                f"[CHUNK {cid}]\n{chunk_texts[cid][:LLM_CHECKER_MAX_CHARS]}"
                for cid in found_ids
            )
            _GROUNDING_FIELDS = {
                "kriterium", "kategorieKriterium",
                "handlungsfeld", "ausschreibungskriterium",
            }
            row_display = {
                k: v for k, v in row.items()
                if k in _GROUNDING_FIELDS
            }
            user_msg = (
                f"Zuschlagskriterium:\n{json.dumps(row_display, ensure_ascii=False, indent=2)}"
                f"\n\nQuell-Chunks:\n{chunks_section}"
            )

            emit_sse(
                "progress",
                f"Verifying row {index + 1}/{len(rows)} (kriteriumId={kriterium_id})…",
                step="row_verification",
            )

            try:
                raw = await complete_async(
                    resolve("checker_model", CHECKER_MODEL),
                    system=_SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": user_msg}],
                )
                parsed = parse_llm_json(raw, caller="row-verifier")
                return index, RowVerificationResult(
                    kriterium_id=kriterium_id,
                    handlungsfeld_id=handlungsfeld_id,
                    grounded=bool(parsed.get("grounded", False)),
                    confidence=parsed.get("confidence"),
                    reason=parsed.get("reason"),
                    chunk_ids_checked=found_ids,
                    chunk_ids_missing=missing_ids,
                ), False
            except Exception as exc:
                logger.warning("Row verification failed for kriteriumId=%s: %s", kriterium_id, exc, exc_info=True)
                return index, None, True  # should_retry

    results: list[RowVerificationResult | None] = [None] * len(rows)
    retry_queue: list[tuple[int, dict]] = []

    tasks = [asyncio.create_task(_verify_one(i, row)) for i, row in enumerate(rows)]
    for coro in asyncio.as_completed(tasks):
        index, result, should_retry = await coro
        if should_retry:
            retry_queue.append((index, rows[index]))
        else:
            results[index] = result

    if retry_queue:
        logger.warning("Retrying row verification for %d rows", len(retry_queue))
        retry_tasks = [asyncio.create_task(_verify_one(i, row)) for i, row in retry_queue]
        for coro in asyncio.as_completed(retry_tasks):
            index, result, should_retry = await coro
            if result is not None:
                results[index] = result

    # Fill any remaining None slots with ungrounded fallback
    for i, r in enumerate(results):
        if r is None:
            kriterium_id = str(rows[i].get("kriteriumId", f"row_{i}"))
            results[i] = RowVerificationResult(
                kriterium_id=kriterium_id,
                handlungsfeld_id=str(rows[i].get("handlungsfeldId", "?")),
                grounded=False,
                reason="Verifizierung fehlgeschlagen nach Wiederholungsversuch.",
                chunk_ids_checked=[],
                chunk_ids_missing=rows[i].get("chunk_ids", []),
            )

    grounded_count = sum(1 for r in results if r and r.grounded)
    logger.info("Row verification: %d/%d rows grounded", grounded_count, len(rows))
    return results  # type: ignore[return-value]
