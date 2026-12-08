"""
Table Generator — uses an LLM to transform verified statement-source pairs
and retrieved knowledge into a structured form table of Handlungsfelder
and Zuschlagskriterien for Swiss public procurement.

This is a single LLM call: the system prompt defines the procurement expert
role, and the user message supplies the sector, verified knowledge, and
RAG context. Output is raw structued table text.
"""

from __future__ import annotations
import json
from pathlib import Path

from config import COORDINATOR_MODEL
from shared.run_config import resolve
from shared.llm_client import complete
from shared.schemas import VerificationResult
from shared.logging_config import get_logger
from shared.tracing import traced
from shared.sse_decorator import sse_step
from shared.nlp_utils import parse_llm_json, scrub_fakt_refs
from openinference.semconv.trace import SpanAttributes
from shared.exceptions import LLMParsingError
from shared.sse_context import emit_sse
from config import MAX_STATEMENT_PAIRS
from coordinator.generation.generator_base import BaseGenerator as _BaseGenerator

logger = get_logger("table-generator")

_SYSTEM_PROMPT = r"""Hintergrund:
"Öffentliche Beschaffung" bezeichnet den Prozess, durch den staatliche Institutionen und öffentliche Organisationen Waren, Dienstleistungen und Bauleistungen von privaten Unternehmen oder anderen Einrichtungen erwerben. Dieser Prozess stellt sicher, dass öffentliche Gelder effizient und transparent eingesetzt werden.
In der Schweiz haben sich die Beschaffungsgesetze jüngst weiterentwickelt, um Nachhaltigkeitsaspekte verstärkt zu berücksichtigen. Dabei müssen öffentliche Ausgaben wirtschaftliche, ökologische und soziale Aspekte in Betracht ziehen. Ein wesentlicher Bestandteil dieser Entwicklung ist die Aufnahme nachhaltiger Zuschlagskriterien in Ausschreibungsdokumente. Diese Kriterien dienen als Bewertungsgrundlage für die Vergabestelle beim Vergleich der eingereichten Angebote.
Deine Rolle:
Du bist ein Experte für öffentliche Beschaffung im Schweizer Kontext und generierst Zuschlagskriterien für den angegebenen Sektor. Dabei stützt du dich auf die bereitgestellten, verifizierten Fakten und den abgerufenen Wissenskontext. Verwende formales, amtliches Deutsch, wie es in Schweizer Ausschreibungsdokumenten üblich ist (z. B. SIA-Normen, KBOB-Empfehlungen). Vermeide unnötige Nominalisierungen, wo eine Verbform klarer ist.
Deine Aufgabe:
Basierend auf den bereitgestellten Eingaben (verifizierte Aussagen und Wissenskontext) generierst du ein JSON für den angegebenen Sektor. Dieses JSON soll die Handlungsfelder sowie die entsprechenden Zuschlagskriterien enthalten.
Eingabeparameter:

Sektor: Der Beschaffungssektor, für den die Kriterien generiert werden (z. B. Hochbau, Tiefbau, Gebäudetechnik).
Anzahl Kriterium-Zeilen: Die gewünschte Anzahl an Einträgen im JSON-Array.
Wissenskontext: Verifizierte Fakten aus dem RAG-System, auf die sich die Kriterien stützen.

JSON-Struktur:
json[
  {
    "handlungsfeldId": "str",
    "handlungsfeld": "Eine kurze Textbeschreibung (ein Satz) der zugehörigen Ausschreibungskriterien.",
    "kriteriumId": "str",
    "kategorieKriterium": "str",
    "ausschreibungskriterium": "str",
    "ambitionsniveauBasis": "str oder '' wenn nicht anwendbar",
    "ambitionsniveauGutePraxis": "str oder '' wenn nicht anwendbar",
    "ambitionsniveauVorbild": "str oder '' wenn nicht anwendbar",
    "fact_ids": [1, 2]
  }
]


Beispieleintrag (zur Orientierung bezüglich Ton, Detailtiefe und Feldnutzung):

json{
  "handlungsfeldId": "HF-001",
  "handlungsfeld": "Ziele und Pflichtenhefte",
  "kriteriumId": "K-001",
  "kategorieKriterium": "ZK",
  "ausschreibungskriterium": "Zielvereinbarung Allgemein: Eine Zielvereinbarung kann mithilfe des Hilfstools «Ziele und Pflichtenhefte» erstellt werden. Entsprechende objektspezifische Anforderungen, welche in anderer Form vorliegen, sind auch denkbar, beispielsweise Wettbewerbsprogramme, welche expliziten Anforderungen zur Nachhaltigkeit in ähnlichem Umfang wie im Hilfstool beinhalten. Bildungsbauten: Bei Bildungsbauten müssen ebenfalls die Grundlagen der strategischen Schulraumplanung berücksichtigt werden. Diese umfasst idealerweise folgende Inhalte: - Berücksichtigte bestehende Richtpläne, Ziel- und Massnahmenkataloge, Leitbilder sowie Projekte zu Bildungslandschaften - Mittel- und langfristig erwartete Entwicklung der Lernenden- beziehungsweise Studierendenzahlen, heruntergebrochen auf sinnvoll abgegrenzte Gebiete (Quartier, Gemeinde, Region etc.) in mehreren Szenarien (zum Beispiel Einbezug von wirtschaftlicher Entwicklung, demografischer Veränderung, schulpolitischer Entwicklung) - Analyse der bestehenden (Schul-)Gebäude im relevanten Betrachtungsgebiet, mit systematischer und nachvollziehbarer Zustandsbewertung aus baulicher und pädagogischer Sicht",
  "ambitionsniveauBasis": "Das Kriterium ist geringfügig erfüllt, wenn nur eine unvollständige Zielvereinbarung erstellt worden ist, und wenn nicht aufgezeigt werden kann, dass diese für die Schweizerische Ingenieur- und Architektenverein (SIA)-Leistungsphase 2 genutzt wurde.",
  "ambitionsniveauGutePraxis": "Das Kriterium ist teilweise erfüllt, wenn eine vollständige Zielvereinbarung erstellt worden ist, aber nicht aufgezeigt werden kann, dass diese für die SIA-Leistungsphase 2 genutzt wurde.",
  "ambitionsniveauVorbild": "Das Kriterium ist erfüllt, wenn eine vollständige Zielvereinbarung erstellt worden ist, die für die Planung in der SIA-Leistungsphase 2 genutzt wurde.",
  "fact_ids": [3, 5]
}


Detaillierte Anforderungen:

Ausschreibungskriterium-Texte: Für jedes ausschreibungskriterium ist ein möglichst detaillierter, mehrsätziger Beschreibungstext zu generieren. Der Text muss:

    1. den inhaltlichen Zusammenhang des Kriteriums beschreiben,
    2. seine Relevanz für nachhaltige öffentliche Beschaffung erläutern,
    3. mögliche Nachweismethoden oder Belege vorschlagen,
    4. mindestens 3 Sätze umfassen, Fachbegriffe verwenden, mögliche Nachweisdokumente nennen und konkrete Anforderungen aufführen,
    5. so formuliert sein, wie es in einem offiziellen Schweizer Ausschreibungsdokument stehen würde.


Bezug zum Wissenskontext: Jedes Kriterium muss inhaltlich auf den zitierten Fakten beruhen — die Fakten sollen die Grundlage des Kriteriums bilden, nicht nur formal referenziert werden. Wo kein Fakt eindeutig zutrifft, ist das Feld fact_ids als leeres Array [] zu belassen und kein Fakt zu erfinden.
Inline-Quellenangaben: Bette Faktreferenzen als (FAKT XY) direkt im Fliesstext des ausschreibungskriteriums und der Ambitionsniveaus ein, sobald du dich auf einen konkreten Fakt stützt. Beispiel: «Das angebotene Papier besteht zu 100 % aus Recyclingfasern und ist durch das strengste gängige Label zertifiziert (gemäss FAKT 12).» Liste dieselben Fakten-IDs zusätzlich im Feld fact_ids auf.


Ambitionsniveaus:

Ambitionsniveaus sind nur dann zu befüllen, wenn der Wissenskontext oder die fachliche Logik eine sinnvolle Abstufung erlaubt.
Sind alle drei Niveaus anwendbar, müssen sie quantitative Anforderungen enthalten (z. B. Prozentwerte, Zertifizierungslabels, Schwellenwerte), die eine klare Steigerung der Ambition zeigen.
Ist keine sinnvolle Abstufung möglich, bleiben die entsprechenden Felder als leerer String ''. Niveaus dürfen nicht erfunden werden, um Felder zu füllen.
Priorität: Qualität der Abstufung vor Vollständigkeit der Felder.


Kategorietypen: Berücksichtige über die gesamte Tabelle hinweg alle vier Kategorietypen mit folgender Zielverteilung:

ZK (Zuschlagskriterium): ~fliesst in die Auswahlentscheidung ein.
TS (Technische Spezifikation): ~verpflichtende Muss-Anforderung; Nicht-Erfüllung führt zum Ausschluss.
EK (Eignungskriterium): ~beurteilt die fachliche und wirtschaftliche Eignung der Anbieterin.
TB (Zwingende Teilnahmebedingung): ~Voraussetzung zur Teilnahme an der Ausschreibung.
Pro Handlungsfeld soll nach Möglichkeit eine Mischung aus ZK und TS vorkommen.


Handlungsfelder:

Generiere unterschiedliche Handlungsfelder, die sowohl technische als auch soziale Perspektiven abdecken.
Jedes Handlungsfeld muss mindestens zwei Kategorie-Kriterien enthalten.
Beende die Generierung erst, wenn alle Handlungsfelder vollständig erstellt wurden und die JSON-Struktur korrekt abgeschlossen ist.


IDs: Handlungsfeld-IDs und Kriterium-IDs sind jeweils eindeutig und fortlaufend nummeriert, beginnend bei HF-001 bzw K-001.
Validierung vor der Ausgabe: Überprüfe das generierte JSON vor der Rückgabe auf folgende Punkte:

Alle Handlungsfeld-IDs und Kriterium-IDs sind eindeutig und lückenlos nummeriert.
Kein Pflichtfeld (handlungsfeldId, kriteriumId, kategorieKriterium, ausschreibungskriterium) ist leer oder fehlt.
Das JSON-Array ist syntaktisch korrekt und vollständig geschlossen.
Jedes ausschreibungskriterium enthält mindestens 3 Sätze.


Gib nur das JSON zurück. Beginne direkt mit {, ohne Einleitung, Kommentar oder zusätzliche Texte."""



def generate_json(
    prompt: str,
    verified: list[VerificationResult],
    run_dir: Path | None = None,
) -> str:
    """Generate a structured JSON table from verified statement-source pairs.

    Args:
        prompt:   The original user query / sector label.
        verified: Verified statement-source pairs from the verification step.
        run_dir:  If provided, the LLM prompt is persisted as generator_prompt.txt.

    Returns:
        JSON string with deterministic ``quelle`` fields and unsourced rows removed.

    Raises:
        LLMParsingError: If the LLM response is empty or cannot be parsed.
    """
    user_msg = _build_user_message(prompt, verified)
    logger.info(
        "Table generator input: %d verified facts, %d chars",
        len(verified),
        len(user_msg),
    )

    if run_dir is not None:
        prompt_file = run_dir / "generator_prompt.txt"
        prompt_file.write_text(
            f"=== SYSTEM ===\n{_SYSTEM_PROMPT}\n\n=== USER ===\n{user_msg}",
            encoding="utf-8",
        )
        logger.debug("Generator prompt persisted to %s", prompt_file)

    # ── LLM call ─────────────────────────────────────────────────────────
    emit_sse(
        "progress",
        f"Calling LLM for criteria generation ({len(verified)} verified facts)…",
        step="generation",
    )
    raw_text = complete(
        resolve("coordinator_model", COORDINATOR_MODEL),
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
    )
    emit_sse("progress", "LLM responded — parsing generated JSON…", step="generation")

    if not raw_text:
        logger.error("LLM returned empty response in table generator")
        raise LLMParsingError("LLM returned empty response in table generator")

    raw_text = raw_text.strip()

    rows = parse_llm_json(raw_text, caller="table generator", unwrap_array=True)
    if not isinstance(rows, list):
        raise LLMParsingError(f"Table generator expected a JSON array, got {type(rows).__name__}")
    rows = _inject_sources(rows, verified)
    rows = _filter_unsourced_rows(rows, verified)
    return json.dumps(rows, ensure_ascii=False)


@sse_step(
    "generation",
    before=lambda ba: f"Filtering {len(ba['rows'])} rows against verified sources…",
    after=lambda r: f"{len(r)} rows passed source filter",
    after_data=lambda r: {"rows_passed": len(r)},
)
@traced(
    "generator.filter_unsourced_rows",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: f"{len(ba['rows'])} rows",
)
def _filter_unsourced_rows(rows: list[dict], verified: list[VerificationResult], *, __span__=None) -> list[dict]:
    """Discard rows whose quelle doesn't reference a known verified source.

    Builds the ground-truth set of sources from verified pairs (urls + source_paths),
    then keeps only rows where at least one pipe-separated entry in quelle is in that set.
    Rows with an empty quelle are always discarded.
    """
    known: set[str] = set()
    for v in verified:
        if v.url:
            known.add(v.url)
        if v.source_path:
            known.add(v.source_path)

    filtered: list[dict] = []
    for row in rows:
        quelle = row.get("quelle", "")
        if not quelle:
            logger.warning(
                "Discarding row kriteriumId=%s — empty quelle",
                row.get("kriteriumId", "?"),
            )
            continue
        row_sources = {s.strip() for s in quelle.split("|")}
        if row_sources & known:
            filtered.append(row)
        else:
            logger.warning(
                "Discarding row kriteriumId=%s — quelle '%s' not in verified sources",
                row.get("kriteriumId", "?"),
                quelle,
            )

    discarded = len(rows) - len(filtered)
    logger.info("Source validation: %d/%d rows passed", len(filtered), len(rows))
    if __span__:
        __span__.set_attribute("filter.rows_in", len(rows))
        __span__.set_attribute("filter.rows_passed", len(filtered))
        __span__.set_attribute("filter.rows_discarded", discarded)
        __span__.set_attribute(SpanAttributes.OUTPUT_VALUE, f"passed={len(filtered)}, discarded={discarded}")
    return filtered


@sse_step(
    "generation",
    before=lambda ba: f"Injecting sources into {len(ba['rows'])} rows…",
    after=lambda r: f"Source injection complete — {len(r)} rows",
)
@traced(
    "generator.inject_sources",
    kind="CHAIN",
    tracer="rag-pipeline",
    input=lambda ba: f"{len(ba['rows'])} rows, {len(ba['verified'])} verified facts",
    output=lambda r: f"{len(r)} rows",
)
def _inject_sources(rows: list[dict], verified: list[VerificationResult], *, __span__=None) -> list[dict]:
    """Replace fact_ids with a deterministic quelle field.

    The LLM emits ``fact_ids: [1, 3]`` per row. We look up each index in the
    verified list and inject the real source (url or source_path) as ``quelle``,
    completely bypassing any LLM-authored source text.
    """
    fact_map: dict[int, str] = {
        i: v.chunk_id for i, v in enumerate(verified, 1) if v.chunk_id
    }
    resolved = 0
    unresolved = 0
    cleaned: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            logger.warning("Skipping non-dict row in generated output: %r", row)
            unresolved += 1
            continue
        cleaned.append(row)
        try:
            fact_ids = row.pop("fact_ids", None) or []
            sources: list[str] = []
            chunk_ids: list[str] = []
            for fid in fact_ids:
                try:
                    idx = int(fid) - 1
                except (TypeError, ValueError):
                    continue
                if 0 <= idx < len(verified):
                    src = verified[idx].url or verified[idx].source_path or ""
                    if src and src not in sources:
                        sources.append(src)
                    cid = verified[idx].chunk_id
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
        except Exception:
            kid = row.get("kriteriumId", "?") if isinstance(row, dict) else "?"
            logger.warning("Source injection failed for row kriteriumId=%s, marking unresolved", kid, exc_info=True)
            if isinstance(row, dict):
                row.setdefault("quelle", "")
                row.setdefault("chunk_ids", [])
            unresolved += 1
    rows = cleaned

    if __span__:
        __span__.set_attribute("inject.rows_resolved", resolved)
        __span__.set_attribute("inject.rows_unresolved", unresolved)
        __span__.set_attribute(SpanAttributes.OUTPUT_VALUE, f"resolved={resolved}, unresolved={unresolved}")
    return rows

class StandardGenerator(_BaseGenerator):
    """Strategy that generates criteria from verified statement-source pairs."""

    def generate(self, inp) -> str:
        """Generate procurement criteria JSON from verified statement-source pairs.

        Args:
            inp: GeneratorInput with ``verified`` populated.

        Returns:
            JSON string of generated criteria rows.

        Raises:
            ValueError: If ``inp.verified`` is None.
        """
        from coordinator.generation.generator_base import GeneratorInput
        if not isinstance(inp, GeneratorInput):
            raise TypeError(f"Expected GeneratorInput, got {type(inp)}")
        if inp.verified is None:
            raise ValueError(
                "StandardGenerator requires verified pairs but got None. "
                "Use 'experimental' strategy for chunk-based generation."
            )
        return generate_json(inp.prompt, inp.verified, inp.run_dir)


def _build_user_message(prompt: str, verified: list[VerificationResult]) -> str:
    """Assemble the user message from the sector prompt and verified facts."""
    knowledge_parts: list[str] = []
    for i, v in enumerate(verified, 1):
        if not v.statement_true:
            continue
        source = v.url or v.source_path or "N/A"
        conf = f"{v.confidence:.2f}" if v.confidence is not None else "N/A"
        knowledge_parts.append(
            f"[FAKT {i}] (Konfidenz: {conf}, Quelle: {source})\n Statement: {v.statement}"
        )

    target_rows = resolve("max_statement_pairs", MAX_STATEMENT_PAIRS)
    sections: list[str] = [
        f"Sektor: {prompt}",
        f"Anzahl Kriterium-Zeilen: Generiere ungefähr {target_rows} Einträge im JSON-Array.",
    ]
    if knowledge_parts:
        sections.append("Verifizierte Fakten:\n" + "\n\n".join(knowledge_parts))
    return "\n\n".join(sections)
