"""Table-level diversity evaluation.

Runs a single LLM call over the full set of generated criteria rows to score
how thematically diverse the table is on a 1-5 scale (5 = broad, distinct
themes; 1 = strongly redundant rows). Complements the per-row evaluation.
"""

from __future__ import annotations

import json
from typing import Any

from shared.llm_client import complete_async
from shared.nlp_utils import parse_llm_json, strip_chunk_refs
from shared.schemas import TableSimilarityResult
from shared.logging_config import get_logger

logger = get_logger("table-similarity")

_MAX_AUSSCHREIBUNG_CHARS = 500

_PROMPT = """Du bist ein strenger Qualitätsprüfer für automatisch generierte Ausschreibungskriterien im Bereich nachhaltige öffentliche Beschaffung in der Schweiz. Deine Aufgabe ist die Beurteilung der thematischen Breite einer ganzen Kriterien-Tabelle.

**WICHTIG**: Befolge das Antwortformat EXAKT wie unten angegeben.

**Bewertungsskala** (verbindlich, 1-5):
- 5 = Ausgezeichnet: Jede Zeile behandelt ein eigenständiges Thema, breite Abdeckung, keine Redundanz.
- 4 = Gut: Weitgehend unterschiedliche Themen, vereinzelte leichte Überschneidungen.
- 3 = Ausreichend: Mehrere Zeilen mit erkennbarer thematischer Nähe, aber noch unterscheidbar.
- 2 = Mangelhaft: Deutliche Redundanz, mehrere Zeilen behandeln im Kern dasselbe.
- 1 = Ungenügend: Massive Dopplungen, Zeilen sind grossteils inhaltlich austauschbar.

**Kalibrierungsregel**: Nutze die volle Skala. 5 ist selten und nur gerechtfertigt, wenn die Tabelle wirklich ein breites Spektrum unterschiedlicher Anforderungen abdeckt. Wenn deine Begründung konkrete Dopplungen oder enge thematische Nachbarschaft beschreibt, MUSS der Score ≤ 3 sein. Vermeide Tendenz zur Mitte.

**Beurteilungskriterien**:
- Behandeln verschiedene Zeilen denselben Sachverhalt mit lediglich anderer Formulierung?
- Decken die Kriterien insgesamt unterschiedliche Aspekte des Beschaffungsgegenstands ab (z.B. Materialien, Energie, Soziales, Logistik, Rückführung) oder konzentrieren sie sich auf wenige Themen?
- Unterschiedliche Ambitionsniveaus desselben Themas sind NICHT als eigene Zeile zu zählen – sie sind Teil eines einzelnen Kriteriums und nicht relevant für diese Bewertung.

**ANTWORTFORMAT** (EXAKT befolgen). Gib nur das JSON zurück, keine Prosa ausserhalb des JSON.

  {
    "diversitaetsscore": 1,
    "begruendung": "[2-4 Sätze: Welche Themen werden abgedeckt? Gibt es erkennbare Dopplungen? Wie breit ist die Tabelle insgesamt?]"
  }

Beurteile bitte die folgende Tabelle:

"""


def _slim_row(row: dict[str, Any]) -> dict[str, Any]:
    """Reduce a row to the fields relevant for diversity judgment."""
    cleaned = strip_chunk_refs(row)
    ausschr = cleaned.get("ausschreibungskriterium") or ""
    if isinstance(ausschr, str) and len(ausschr) > _MAX_AUSSCHREIBUNG_CHARS:
        ausschr = ausschr[:_MAX_AUSSCHREIBUNG_CHARS] + " […]"
    return {
        "kriteriumId": cleaned.get("kriteriumId"),
        "handlungsfeld": cleaned.get("handlungsfeld"),
        "kategorieKriterium": cleaned.get("kategorieKriterium"),
        "kriterium": cleaned.get("kriterium"),
        "ausschreibungskriterium": ausschr,
    }


async def evaluate_table_similarity(
    rows: list[dict[str, Any]],
    model: str,
) -> TableSimilarityResult | None:
    """Score the full table on a 1-5 diversity scale via a single LLM call.

    Returns None on parse/LLM failure (after one retry). Does not raise — the
    main per-row evaluation should remain unaffected by failures here.
    """
    if not rows:
        return None

    if len(rows) < 2:
        return TableSimilarityResult(
            diversitaetsscore=5,
            begruendung="Tabelle enthält nur eine Zeile – Diversität nicht bewertbar, daher Maximalwert.",
        )

    slim_table = [_slim_row(r) for r in rows]
    user_message = _PROMPT + json.dumps(slim_table, ensure_ascii=False, indent=2)

    for attempt in (1, 2):
        try:
            raw = await complete_async(
                model,
                messages=[{"role": "user", "content": user_message}],
            )
            parsed = parse_llm_json(raw, caller="table-similarity")
            return TableSimilarityResult.model_validate(parsed)
        except Exception:
            logger.warning(
                "Table similarity evaluation failed (attempt %d/2)", attempt, exc_info=True
            )

    return None
