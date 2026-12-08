"""Shared helpers for the Tree-of-Thoughts BFS generators.

`generator_tot_bfs.py` (top-down) and `generator_tot_reverse.py` (bottom-up)
both rely on the same fact-store construction, source-injection, parallel
LLM dispatch, and response-parsing utilities. They live here to keep the
two strategy implementations focused on their algorithmic differences.
"""

from __future__ import annotations

import asyncio
import json
import re
from enum import Enum
from typing import Any

from config import COORDINATOR_MODEL
from shared.run_config import resolve
from shared.llm_client import complete_async
from shared.schemas import RagChunk, VerificationResult, WebSearchRawResponse
from shared.logging_config import get_logger
from shared.nlp_utils import parse_llm_json, scrub_fakt_refs
from shared.exceptions import LLMParsingError

logger = get_logger("generator-tot-common")


# ---------------------------------------------------------------------------
# Adaptive threshold tracker (DPTS, Eq. 2 — Ding et al., ACL 2025)
#
# θes (Early Stop): λes × mean(observed) while t ≤ t_star, then max(observed)
# θds (Deep Seek):  λds × mean(observed) always
#
# Two separate instances are used per DFS run: one for L2 scores, one for L3.
# ---------------------------------------------------------------------------

class AdaptiveThresholds:
    """DPTS-style adaptive thresholds for EXPLOIT / EXPLORE / STOP classification.

    Maintains a running list of observed scores and computes θes / θds dynamically.
    The Early Stop threshold tightens over time: mean-based for the first t_star
    observations, then switches to a percentile of observed scores (default P80)
    so a single outlier doesn't permanently saturate the threshold.

    Deviations from raw DPTS (Ding et al., ACL 2025, Eq. 2):
      • Post-warm-up θes uses a percentile instead of max(scores). Robust to outliers.
      • An explore_band_width parameter widens the gap between θes and θds so the
        EXPLORE band is non-trivial when scores are quantized (LLM evaluator output).
      • A score_ceiling clamp keeps EXPLOIT reachable when scores saturate at the
        evaluator's maximum value.
    """

    def __init__(
            self,
            lambda_es: float = 0.8,
            lambda_ds: float = 1.10,
            t_star: int = 5,
            static_es_fallback: float = 7.0,
            static_ds_fallback: float = 9.0,
            score_ceiling: float = 10.0,
            explore_band_width: float = 2.5,
            es_percentile: float = 0.80,
    ) -> None:
        self._scores: list[float] = []
        self._lambda_es = lambda_es
        self._lambda_ds = lambda_ds
        self._t_star = t_star
        self._static_es_fallback = static_es_fallback
        self._static_ds_fallback = static_ds_fallback
        self._score_ceiling = score_ceiling
        self._explore_band_width = explore_band_width
        self._es_percentile = es_percentile

    def observe(self, score: float) -> None:
        self._scores.append(score)

    @property
    def t(self) -> int:
        return len(self._scores)

    def theta_ds(self) -> float:
        """Deep Seek threshold — clamped to score_ceiling so EXPLOIT stays reachable."""
        if not self._scores:
            return self._static_ds_fallback
        mean = sum(self._scores) / len(self._scores)
        return min(self._lambda_ds * mean, self._score_ceiling)

    def theta_es(self) -> float:
        """Early Stop threshold — kept at least explore_band_width below θds so the
        EXPLORE zone is wide enough to catch criteria under quantized scoring.
        """
        if not self._scores:
            return self._static_es_fallback
        mean = sum(self._scores) / len(self._scores)
        if self.t <= self._t_star:
            raw = self._lambda_es * mean
        else:
            # Percentile instead of max — robust to single-outlier saturation
            sorted_scores = sorted(self._scores)
            idx = max(0, min(len(sorted_scores) - 1,
                             int(self._es_percentile * (len(sorted_scores) - 1))))
            raw = sorted_scores[idx]
        return min(raw, self.theta_ds() - self._explore_band_width)

    @property
    def score_ceiling(self) -> float:
        return self._score_ceiling

    def classify(self, score: float) -> "CriterionMode":
        if score >= self.theta_ds():
            return CriterionMode.EXPLOIT
        if score >= self.theta_es():
            return CriterionMode.EXPLORE
        return CriterionMode.STOP


# ---------------------------------------------------------------------------
# Exploit / explore / stop classification
#
# Inspired by DPTS (Ding et al., ACL 2025, §4.2): nodes are partitioned into
# exploit/explore by confidence and pruned via Early Stop / promoted via Deep
# Seek. Two simplifications vs. the paper:
#   • Thresholds here are static. DPTS Eq. (2) defines θes adaptively as
#     λes · mean(c_i) while t ≤ t*, then max(c_i). We use fixed cutoffs.
#   • Deep Seek in the paper fully reclassifies an explore node into the
#     exploit pool. Our promotion is bounded (1 → at most 2 samples).
# ---------------------------------------------------------------------------

class CriterionMode(str, Enum):
    """L2→L3 routing mode for a criterion.

    Inherits from str so comparisons with plain string literals still work and
    dict key lookups are transparent.
    """
    EXPLOIT = "exploit"
    EXPLORE = "explore"
    STOP    = "stop"


def classify_mode(
        score: float,
        exploit_t: float,
        explore_t: float,
) -> CriterionMode:
    if score >= exploit_t:
        return CriterionMode.EXPLOIT
    if score >= explore_t:
        return CriterionMode.EXPLORE
    return CriterionMode.STOP


# ---------------------------------------------------------------------------
# Fact-id resolution
# ---------------------------------------------------------------------------

def _resolve_fact_id_to_int(
        fid: int | str,
        chunk_id_to_idx: dict[str, int],
) -> int | None:
    """Resolve a fact_id to its 1-based integer index.

    The LLM may return:
      - a plain integer (``"3"``) — the expected case
      - a hex chunk_id (``"e32d05fbf404"``) — direct secondary lookup
      - a mixed ``"{n}_{chunk_id}"`` format — extract the suffix and retry
    Returns None when the id cannot be resolved.
    """
    try:
        return int(fid)
    except (TypeError, ValueError):
        pass
    fid_str = str(fid).strip()
    # Handle "FAKT 7", "FAKT7", "fakt 7" — produced when the model copies inline citations
    fakt_match = re.match(r"(?i)fakt\s*(\d+)", fid_str)
    if fakt_match:
        return int(fakt_match.group(1))
    idx = chunk_id_to_idx.get(fid_str)
    if idx is not None:
        return idx
    if "_" in fid_str:
        _, _, cid_part = fid_str.partition("_")
        idx = chunk_id_to_idx.get(cid_part)
        if idx is not None:
            return idx
    return None


# ---------------------------------------------------------------------------
# FactStore
# ---------------------------------------------------------------------------

class FactStore:
    """Index of individual facts keyed by 1-based fact_id.

    Built once from the same source data that produces the full wissenskontext
    string.  Downstream calls (L2 evaluate, L3 generate/evaluate) receive only
    the facts referenced by each criterion's fact_ids instead of the full
    context, reducing token costs without changing L1 or L2 generate.
    """

    def __init__(
            self,
            entries: dict[int, str],
            full_wissenskontext: str,
            chunk_id_to_idx: dict[str, int] | None = None,
            sources: dict[int, tuple[str, str]] | None = None,
    ) -> None:
        self._entries = entries
        self._full = full_wissenskontext
        self._chunk_id_to_idx: dict[str, int] = chunk_id_to_idx or {}
        self._sources: dict[int, tuple[str, str]] = sources or {}

    @property
    def chunk_id_to_idx(self) -> dict[str, int]:
        """Mapping from chunk_id string to 1-based fact index."""
        return self._chunk_id_to_idx

    def source(self, idx: int) -> tuple[str, str] | None:
        """Return the (src_path_or_url, chunk_id) for a 1-based fact index."""
        return self._sources.get(idx)

    @property
    def full(self) -> str:
        """The complete wissenskontext string (all facts joined)."""
        return self._full

    def subset(self, fact_ids: list[int | str] | None = None) -> str:
        """Return a knowledge_context containing only the requested fact_ids.

        Falls back to the full knowledge_context when fact_ids is None, empty,
        or none of the IDs resolve to a known entry (e.g. LLM hallucinated an
        out-of-range ID).
        """
        if not fact_ids:
            return self._full

        parts: list[str] = []
        for fid in fact_ids:
            idx = _resolve_fact_id_to_int(fid, self._chunk_id_to_idx)
            if idx is None:
                logger.warning("Problem resolving %s", fid)
                continue
            entry = self._entries.get(idx)
            if entry is not None:
                parts.append(entry)

        return "\n\n".join(parts) if parts else self._full


# ---------------------------------------------------------------------------
# Wissenskontext builders
# ---------------------------------------------------------------------------

def _build_fact_store_from_chunks(
        chunks: list[RagChunk],
        web_raw: WebSearchRawResponse | None = None,
) -> FactStore:
    entries: dict[int, str] = {}
    chunk_id_to_idx: dict[str, int] = {}
    sources: dict[int, tuple[str, str]] = {}
    fact_index = 1
    for chunk in chunks:
        cid = chunk.chunk_id or "?"
        entries[fact_index] = f"[FAKT {fact_index}] (Chunk-ID: {cid})\n{chunk.chunk}"
        if chunk.chunk_id:
            chunk_id_to_idx[chunk.chunk_id] = fact_index
        sources[fact_index] = (chunk.source_path or "", chunk.chunk_id or "")
        fact_index += 1
    if web_raw:
        for result in web_raw.results:
            cid = result.chunk_id or "?"
            entries[fact_index] = f"[FAKT {fact_index}] (Chunk-ID: {cid})\n{result.content}"
            if result.chunk_id:
                chunk_id_to_idx[result.chunk_id] = fact_index
            sources[fact_index] = (result.url or "", result.chunk_id or "")
            fact_index += 1
    full = "\n\n".join(entries[k] for k in sorted(entries))
    return FactStore(entries, full, chunk_id_to_idx, sources)


def _build_fact_store_from_verified(verified: list[VerificationResult]) -> FactStore:
    entries: dict[int, str] = {}
    chunk_id_to_idx: dict[str, int] = {}
    sources: dict[int, tuple[str, str]] = {}
    fact_index = 1
    for v in verified:
        if not v.statement_true:
            continue
        src = v.url or v.source_path or "N/A"
        conf = f"{v.confidence:.2f}" if v.confidence is not None else "N/A"
        entries[fact_index] = f"[FAKT {fact_index}] (Konfidenz: {conf}, Quelle: {src})\n Statement: {v.statement}"
        if v.chunk_id:
            chunk_id_to_idx[v.chunk_id] = fact_index
        sources[fact_index] = (v.url or v.source_path or "", v.chunk_id or "")
        fact_index += 1
    full = "\n\n".join(entries[k] for k in sorted(entries))
    return FactStore(entries, full, chunk_id_to_idx, sources)


# ---------------------------------------------------------------------------
# Source injection
# ---------------------------------------------------------------------------

def _inject_sources(rows: list[dict], fact_store: FactStore) -> list[dict]:
    fact_map: dict[int, str] = {
        idx: cid for idx, (_, cid) in fact_store._sources.items() if cid
    }
    for row in rows:
        fact_ids = row.pop("fact_ids", None) or []
        sources: list[str] = []
        chunk_ids: list[str] = []
        for fid in fact_ids:
            idx = _resolve_fact_id_to_int(fid, fact_store.chunk_id_to_idx)
            if idx is None:
                logger.debug("Skipping unresolvable fact_id: %s", fid)
                continue
            entry = fact_store.source(idx)
            if entry is None:
                continue
            src, cid = entry
            if src and src not in sources:
                sources.append(src)
            if cid and cid not in chunk_ids:
                chunk_ids.append(cid)
        row["quelle"] = " | ".join(sources) if sources else ""
        row["chunk_ids"] = chunk_ids
        scrub_fakt_refs(row, fact_map)
    return rows


def _filter_unsourced(rows: list[dict], log_prefix: str = "ToT") -> list[dict]:
    filtered = [r for r in rows if r.get("quelle")]
    discarded = len(rows) - len(filtered)
    if discarded:
        logger.info(
            "%s: discarded %d out of %d rows with empty quelle",
            log_prefix, discarded, len(rows),
        )
    return filtered


# ---------------------------------------------------------------------------
# Async LLM helpers
# ---------------------------------------------------------------------------

async def _llm(
    prompt: str,
    *,
    system: str = "",
    cached_context: str | None = None,
    temperature: float | None = None,
) -> str:
    model = resolve("coordinator_model", COORDINATOR_MODEL)
    return await complete_async(
        model,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        cached_context=cached_context,
        temperature=temperature,
    )


async def _llm_parallel(
    prompt: str,
    n: int,
    *,
    system: str = "",
    cached_context: str | None = None,
    temperature: float | None = None,
) -> list[str]:
    """Dispatch *n* parallel LLM calls; raises only when every call failed."""
    tasks = [asyncio.create_task(_llm(prompt, system=system, cached_context=cached_context, temperature=temperature)) for _ in range(n)]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    valid = [r for r in results if not isinstance(r, Exception)]
    if not valid:
        raise LLMParsingError("All parallel LLM calls failed")
    return valid


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------

def _parse_json(text: str, caller: str) -> Any:
    return parse_llm_json(text, caller=caller)


def _extract_score(text: str) -> float:
    match = re.search(r"Gesamtbewertung:\s*(\d+)/10", text, re.IGNORECASE)
    if not match:
        logger.warning(
            "ToT: could not parse 'Gesamtbewertung: N/10' from evaluator response (head=%r)",
            text[:160],
        )
        return 0.0
    return float(match.group(1))


def _extract_best_set(text: str) -> int:
    match = re.search(r"Das beste Set ist Set\s*(\d+)", text, re.IGNORECASE)
    if not match:
        logger.warning(
            "ToT: could not parse 'Das beste Set ist Set N' from vote response — defaulting to set 0 (head=%r)",
            text[:160],
        )
        return 0
    return int(match.group(1)) - 1


# Type alias for L1 candidates info passed to tree visualization
_L1CandidatesInfo = list[tuple[list[dict], int]]


# ---------------------------------------------------------------------------
# Shared prompt builders (used by both ToT-BFS and ToT-DFS)
# ---------------------------------------------------------------------------

class _PromptBuilder:
    """Prompt fragments for ToT generators.

    Each method returns a (system, user) tuple.  The caller passes the large
    knowledge blob separately as ``cached_context=knowledge_context`` to
    ``_llm`` / ``_llm_parallel`` so it can be cached by the provider.
    """

    # ── Level 1 ──────────────────────────────────────────────────────────────

    @staticmethod
    def l1_generate(sector: str, n_hf: int) -> tuple[str, str]:
        system = """Du bist ein sektorspezifischer Experte für nachhaltige öffentliche Beschaffung in der Schweiz.

Aufgabe: Generiere klar voneinander abgetrennte Handlungsfelder basierend auf dem bereitgestellten Wissenskontext.
Jedes Handlungsfeld besteht aus:
  - "name": ein prägnanter Name (max. 5 Wörter)
  - "beschreibung": ein Satz, der den Fokus des Handlungsfeldes beschreibt

Anforderungen:
  - Decke sowohl technische als auch gesellschaftliche/soziale Perspektiven ab.
  - Jedes Handlungsfeld muss im Wissenskontext verankert sein.
  - Keine inhaltlichen Überschneidungen zwischen den Handlungsfeldern.
  - Die Beschreibung darf nicht länger als ein Satz sein.

Antworte ausschliesslich mit einem JSON-Array. Kein Text davor oder danach.
Format:
[
  {"name": "...", "beschreibung": "..."},
  ...
]"""
        user = f"Sektor: {sector}\nGeneriere genau {n_hf} Handlungsfelder."
        return system, user

    @staticmethod
    def l1_evaluate(sector: str, candidate_sets: list[list[dict]]) -> tuple[str, str]:
        system = """Du bewertest Handlungsfeld-Sets für eine Schweizer Ausschreibung.

Bewertungskriterien:
  1. Abdeckung: Werden sowohl technische als auch soziale/gesellschaftliche Aspekte abgedeckt?
  2. Verankerung: Ist jedes Handlungsfeld in den verfügbaren Fakten begründbar?
  3. Trennschärfe: Gibt es keine inhaltlichen Überschneidungen zwischen den Feldern?

Analysiere jedes Set detailliert anhand der drei Kriterien.
Schliesse mit genau dieser Zeile ab: "Das beste Set ist Set {n}" (wobei {n} die Nummer ist)."""

        sets_text = ""
        for i, area_set in enumerate(candidate_sets, start=1):
            sets_text += f"\nSet {i}:\n"
            for area in area_set:
                sets_text += f"  - {area['name']}: {area['beschreibung']}\n"

        user = f'Sektor: {sector}\n\nKandidaten:{sets_text}'
        return system, user

    # ── Level 2 ──────────────────────────────────────────────────────────────

    @staticmethod
    def l2_generate(sector: str, current_area: dict,
                    all_areas: list[dict], k: int) -> tuple[str, str]:
        system = """Du generierst Ausschreibungskriterien für eine Schweizer Ausschreibung in einem spezifischen Handlungsfeld.

Verwende eine ausgewogene Mischung der Kategorietypen:
  ZK  = Zuschlagskriterium (fliesst in Auswahlentscheidung ein)
  TS  = Technische Spezifikation (Muss-Anforderung)
  EK  = Eignungskriterium
  TB  = Zwingende Teilnahmebedingung

Jedes Kriterium enthält:
  - "ausschreibungskriterium": min. 3 Sätze, formelles Schweizer Amtsdeutsch,
    inkl. Nachweismethoden und konkreten Anforderungen; bette Faktreferenzen als
    (FAKT XY) direkt im Fliesstext ein, sobald du dich auf einen konkreten Fakt stützt.
    Beispiel: «...zertifiziert (gemäss FAKT 3).»
  - "kategorieKriterium": ZK | TS | EK | TB
  - "fact_ids": Array der Fakten-IDs aus dem Wissenskontext, die dieses Kriterium stützen

Antworte ausschliesslich mit einem JSON-Array. Kein Text davor oder danach.
Format:
[
  {
    "ausschreibungskriterium": "...",
    "kategorieKriterium": "ZK",
    "fact_ids": [1, 2]
  },
  ...
]"""
        other_areas = [area["name"] for area in all_areas if area["name"] != current_area["name"]]
        other_areas_text = ", ".join(other_areas) if other_areas else "keine"
        user = (
            f"Sektor: {sector}\n"
            f"Aktuelles Handlungsfeld: {current_area['name']} — {current_area['beschreibung']}\n"
            f"Weitere Handlungsfelder (zur Vermeidung von Überschneidungen): {other_areas_text}\n\n"
            f"Generiere genau {k} Ausschreibungskriterien für das aktuelle Handlungsfeld."
        )
        return system, user

    @staticmethod
    def l2_evaluate(area: dict, criterion: dict) -> tuple[str, str]:
        system = """Du bist ein strenger Gutachter für Schweizer Ausschreibungskriterien. Der Standardfall ist ein mittelmässiges Kriterium mit Punktzahl 5— sei skeptisch.

**HARTES AUSSCHLUSSKRITERIUM**: Enthält das Kriterium irgendeine Aussage ohne direkten Faktenbeleg im Wissenskontext, vergib maximal 3 Punkte.

Zitat-Prüfung (PFLICHT vor der Bewertung):
Gehe für jede (FAKT XY)-Referenz wie folgt vor:
  1. Suche [FAKT XY] im Wissenskontext.
  2. Prüfe, ob die Aussage vor der Referenz inhaltlich durch den Fakt gedeckt ist.
  3. Ist der Fakt nicht auffindbar oder deckt er die Aussage nicht → 0 Pkt für Faktenverankerung.

Bewertungsmassstäbe (Gesamtpunkte 1–10):
  1. Faktenverankerung (0–5 Pkt) — WICHTIGSTER FAKTOR
  2. Textqualität (0–2 Pkt): mind. 3 Sätze, formelles Amtsdeutsch, konkrete Nachweise
  3. Kategoriestimmigkeit (0–2 Pkt)
  4. Eigenständigkeit (0–1 Pkt)

Abkürzungen: ZK = Zuschlagskriterium | TS = Technische Spezifikation | EK = Eignungskriterium | TB = Zwingende Teilnahmebedingung

Begründe deine Bewertung kurz je Dimension und weise auf unbelegte Aussagen hin.
Schliesse mit genau dieser Zeile ab: "Gesamtbewertung: {n}/10" (wobei {n} eine ganze Zahl ist)."""

        user = (
            f"Handlungsfeld: {area['name']} — {area['beschreibung']}\n\n"
            f"Kriterium:\n"
            f"Kategorie: {criterion['kategorieKriterium']}\n"
            f"Text: {criterion['ausschreibungskriterium']}\n"
            f"Referenzierte Fakten: {criterion.get('fact_ids', [])}"
        )
        return system, user

    # ── Level 3 ──────────────────────────────────────────────────────────────

    @staticmethod
    def l3_generate(area: dict, criterion: dict) -> tuple[str, str]:
        system = """Du ergänzt Ausschreibungskriterien mit Ambitionsniveaus.

Regeln:
  - Falls keine Informationen im Wissenskontext vorhanden sind, fülle die Niveaus mit leeren Strings.
  - Versuche eine klare quantitative Steigerung zwischen den Niveaus zu formulieren
    (z.B. Prozentwerte, Zertifizierungslabels, konkrete Schwellenwerte nach KBOB/SNBS).
  - Niveaus nicht erfinden, um Felder zu füllen.
  - Bette Faktreferenzen als (FAKT XY) direkt im Fliesstext jedes Niveaus ein.

Antworte ausschliesslich mit einem JSON-Objekt. Kein Text davor oder danach.
Format:
{
  "ambitionsniveauBasis": "...",
  "ambitionsniveauGutePraxis": "...",
  "ambitionsniveauVorbild": "..."
}"""
        user = (
            f"Handlungsfeld: {area['name']}\n"
            f"Kategorie: {criterion['kategorieKriterium']}\n"
            f"Kriterium: {criterion['ausschreibungskriterium']}"
        )
        return system, user

    @staticmethod
    def l3_evaluate(criterion: dict, triplet: dict) -> tuple[str, str]:
        system = """Du bist ein strenger Gutachter für Schweizer Ausschreibungskriterien. Bewerte das folgende Ambitionsniveau-Triplet auf einer Skala von 1 bis 10.

**HARTES AUSSCHLUSSKRITERIUM**: Enthält irgendein Niveau eine konkrete Angabe nicht aus dem Wissenskontext ableitbar, vergib maximal 3 Punkte.

Zitat-Prüfung (PFLICHT): Prüfe jede (FAKT XY)-Referenz gegen den Wissenskontext.

Bewertungsmassstäbe (Gesamtpunkte 1–10):
  1. Verankerung im Wissenskontext (0–7 Pkt) — DOMINANTER FAKTOR
  2. Messbare Stufung (0–3 Pkt): klare quantitative Progression

Benenne explizit, welche Angaben nicht durch den Wissenskontext gedeckt sind.
Schliesse mit genau dieser Zeile ab: "Gesamtbewertung: {n}/10" (wobei {n} eine ganze Zahl ist)."""

        user = (
            f"Kriterium (Kategorie {criterion['kategorieKriterium']}):\n"
            f"{criterion['ausschreibungskriterium']}\n\n"
            f"Ambitionsniveaus:\n"
            f"  Basis:       {triplet['ambitionsniveauBasis'] or '[leer]'}\n"
            f"  Gute Praxis: {triplet['ambitionsniveauGutePraxis'] or '[leer]'}\n"
            f"  Vorbild:     {triplet['ambitionsniveauVorbild'] or '[leer]'}"
        )
        return system, user


# ---------------------------------------------------------------------------
# Shared LLM helpers for individual criterion scoring (used by BFS and DFS)
# ---------------------------------------------------------------------------

async def _score_kriterium(area: dict, knowledge_context: str, criterion: dict) -> tuple[float, dict]:
    system, user = _PromptBuilder.l2_evaluate(area, criterion)
    eval_text = await _llm(user, system=system, cached_context=knowledge_context)
    score = _extract_score(eval_text)
    return score, criterion


async def _generate_and_score_triplet(
        area: dict, criterion: dict, knowledge_context: str,
) -> tuple[float, dict]:
    system, user = _PromptBuilder.l3_generate(area, criterion)
    raw = await _llm(user, system=system, cached_context=knowledge_context)
    try:
        triplet = _parse_json(raw, caller="tot")
    except (json.JSONDecodeError, LLMParsingError):
        return 0.0, {"ambitionsniveauBasis": "", "ambitionsniveauGutePraxis": "", "ambitionsniveauVorbild": ""}

    e_system, e_user = _PromptBuilder.l3_evaluate(criterion, triplet)
    eval_text = await _llm(e_user, system=e_system, cached_context=knowledge_context)
    score = _extract_score(eval_text)
    return score, triplet


# ---------------------------------------------------------------------------
# Shared JSON assembly (used by BFS and DFS)
# ---------------------------------------------------------------------------

def _assemble_json(focus_areas: list[dict], criteria: list[dict]) -> list[dict]:
    area_by_id = {area["handlungsfeldId"]: area for area in focus_areas}
    result = []
    for criterion in criteria:
        area = area_by_id.get(criterion["handlungsfeldId"])
        if area is None:
            logger.warning("ToT: no focus area for criterion %s — skipping", criterion.get("kriteriumId"))
            continue
        result.append({
            "handlungsfeldId": area["handlungsfeldId"],
            "handlungsfeld": area["name"],
            "kriteriumId": criterion["kriteriumId"],
            "kategorieKriterium": criterion["kategorieKriterium"],
            "ausschreibungskriterium": criterion["ausschreibungskriterium"],
            "ambitionsniveauBasis": criterion.get("ambitionsniveauBasis", ""),
            "ambitionsniveauGutePraxis": criterion.get("ambitionsniveauGutePraxis", ""),
            "ambitionsniveauVorbild": criterion.get("ambitionsniveauVorbild", ""),
            "fact_ids": criterion.get("fact_ids", []),
        })
    return result
