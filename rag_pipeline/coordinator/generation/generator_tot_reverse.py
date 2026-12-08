"""
Reverse Tree of Thoughts (BFS) Generator — generates procurement criteria via a
three-level breadth-first Tree of Thoughts approach, bottom-up.

Hierarchy (inverted from tot_bfs.py):
  Level 1 — Ausschreibungskriterien  (generate k candidate sets, vote, keep top beam_width)
                                      each criterion sees the FULL wissenskontext
  Level 2 — Ambitionsniveaus         (per Kriterium: sample k triplets, score, pick best)
                                      each call sees only the facts from the criterion's fact_ids
  Level 3 — Handlungsfelder          (semantic clustering: model sees ALL criteria and groups
                                      them into N buckets; k_hf_candidates groupings are generated
                                      in parallel and the best-scoring one wins)
"""

from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from config import (
    TOT_EXPLOIT_THRESHOLD,
    TOT_EXPLORE_THRESHOLD,
    RTOT_K_KRITERIEN_CANDIDATES,
    RTOT_N_KRITERIEN_PER_SET,
    RTOT_N_VOTES_KRITERIEN,
    RTOT_K_AMBITION,
    RTOT_K_HF_CANDIDATES,
    RTOT_BEAM_WIDTH,
    RTOT_DEPENDENT_CONTEXT,
    RTOT_HF_GROUP_SIZE,
    RTOT_L1_OVERSAMPLE_FACTOR,
)
from shared.run_config import resolve
from shared.schemas import RagChunk, VerificationResult, WebSearchRawResponse
from shared.logging_config import get_logger
from shared.exceptions import LLMParsingError
from shared.sse_context import emit_sse
from shared.tot_html_viz import build_reverse_tot_tree_html
from coordinator.generation.generator_base import BaseGenerator as _BaseGenerator, GeneratorInput
from coordinator.generation.generator_tot_common import (
    CriterionMode,
    FactStore,
    _L1CandidatesInfo,
    _build_fact_store_from_chunks,
    _build_fact_store_from_verified,
    _extract_best_set,
    _extract_score,
    _filter_unsourced,
    _inject_sources,
    _llm,
    _llm_parallel,
    _parse_json,
    classify_mode,
)

logger = get_logger("generator-reverse-tot-bfs")


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class RToTState:
    """Accumulated state flowing bottom-up through the three levels.

    criteria      — set at L1 (the starting point)
    focus_areas   — set at L3 (inferred Handlungsfelder)
    score         — tracks branch quality
    """
    sector: str
    knowledge_context: str
    criteria: list[dict] = field(default_factory=list)
    focus_areas: list[dict] = field(default_factory=list)   # populated at L3
    score: float = 0.0
    parent: RToTState | None = None
    fact_store: FactStore | None = field(default=None, repr=False)
    stopped_criteria: list[dict] = field(default_factory=list)       # L2→L3 stops
    l1_stopped_criteria: list[dict] = field(default_factory=list)    # L1 score-filter drops
    l3_grouping_proposals: list[dict] = field(default_factory=list)  # all L3 proposals (for viz)


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

class _PromptBuilder:
    """Prompt fragments for Reverse ToT-BFS.

    Each method returns a (system, user) tuple.  The caller passes the large
    knowledge blob separately as ``cached_context=knowledge_context`` so it
    can be cached by the provider.  L3 methods (clustering) have no
    knowledge_context and return a plain string.
    """

    # ── Level 1: generate a set of Ausschreibungskriterien ──────────────────

    @staticmethod
    def l1_generate(sector: str, n_kriterien: int) -> tuple[str, str]:
        system = """Du bist ein sektorspezifischer Experte für nachhaltige öffentliche Beschaffung in der Schweiz.

Aufgabe:
Generiere Ausschreibungskriterien basierend auf dem bereitgestellten Wissenskontext.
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
    (dieselben IDs, die du bereits inline im Text verwendet hast)

Anforderungen:
  - Jedes Kriterium muss in den verfügbaren Fakten verankert sein.
  - Decke sowohl technische als auch gesellschaftliche/soziale Perspektiven ab.
  - Keine inhaltlichen Überschneidungen zwischen den Kriterien.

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
        user = f"Sektor: {sector}\nGeneriere genau {n_kriterien} Ausschreibungskriterien."
        return system, user

    # ── Level 1: vote on best criterion set ─────────────────────────────────

    @staticmethod
    def l1_evaluate(sector: str, candidate_sets: list[list[dict]]) -> tuple[str, str]:
        system = """Du bewertest Kriterien-Sets für eine Schweizer Ausschreibung anhand des bereitgestellten Wissenskontexts.

Bewertungskriterien:
  1. Faktenverankerung: Sind alle Kriterien im Wissenskontext begründbar?
  2. Abdeckung: Werden technische und soziale/gesellschaftliche Aspekte abgedeckt?
  3. Trennschärfe: Gibt es keine inhaltlichen Überschneidungen?
  4. Kategorienvielfalt: Ist eine sinnvolle Mischung aus ZK, TS, EK, TB vorhanden?

Analysiere jedes Set detailliert anhand der vier Kriterien.
Schliesse mit genau dieser Zeile ab: "Das beste Set ist Set {n}" (wobei {n} die Nummer ist)."""

        sets_text = ""
        for i, criterion_set in enumerate(candidate_sets, start=1):
            sets_text += f"\nSet {i}:\n"
            for k in criterion_set:
                sets_text += f"  [{k['kategorieKriterium']}] {k['ausschreibungskriterium'][:120]}…\n"

        user = f'Sektor: {sector}\n\nKandidaten:{sets_text}'
        return system, user

    # ── Level 1: score an individual criterion ───────────────────────────────

    @staticmethod
    def l1_evaluate_criterion(criterion: dict) -> tuple[str, str]:
        system = """Du bist ein strenger Gutachter für Schweizer Ausschreibungskriterien. Bewerte das folgende Kriterium auf einer Skala von 1 bis 10.

**HARTES AUSSCHLUSSKRITERIUM**: Enthält das Kriterium eine konkrete Angabe (Prozentwert, Label, Schwellenwert), die sich NICHT aus dem Wissenskontext ableiten lässt, vergib maximal 3 Punkte.

Zitat-Prüfung (PFLICHT vor der Bewertung):
Das Kriterium enthält möglicherweise inline-Quellenangaben im Format (FAKT XY).
Gehe für jede solche Referenz wie folgt vor:
  1. Suche [FAKT XY] im bereitgestellten Wissenskontext.
  2. Prüfe, ob die Aussage inhaltlich durch den Fakt gedeckt ist.
  3. Ist der Fakt nicht auffindbar oder missrepräsentiert → vergib 0 Punkte für Verankerung.

Bewertungsmassstäbe (Gesamtpunkte 1–10):

  1. Verankerung im Wissenskontext (0–7 Pkt) — DOMINANTER FAKTOR:
     - 0 Pkt: Keine Verankerung; alle Angaben erfunden.
     - 1–3 Pkt: Schwache Verankerung; wichtige Aussagen nicht belegbar.
     - 4–6 Pkt: Teilweise verankert; einige unbelegte Details.
     - 7 Pkt: Vollständig und präzise durch Fakten gedeckt.

  2. Spezifität und Messbarkeit (0–3 Pkt):
     - 0 Pkt: Vage, keine konkreten Anforderungen.
     - 1 Pkt: Qualitative Anforderungen ohne messbare Grössen.
     - 2 Pkt: Klare Anforderungen mit teilweise konkreten Werten.
     - 3 Pkt: Vollständig messbare, nachweisbare Anforderungen.

Schliesse mit genau dieser Zeile ab: "Gesamtbewertung: {n}/10" (wobei {n} eine ganze Zahl ist)."""
        user = (
            f"Kriterium (Kategorie {criterion.get('kategorieKriterium', '?')}):\n"
            f"{criterion.get('ausschreibungskriterium', '')}"
        )
        return system, user

    # ── Level 2: generate Ambitionsniveaus for one criterion ─────────────────

    @staticmethod
    def l2_generate(criterion: dict) -> tuple[str, str]:
        system = """Du ergänzt Ausschreibungskriterien mit Ambitionsniveaus basierend auf dem bereitgestellten Wissenskontext.

Regeln:
  - Falls keine Informationen im Wissenskontext vorhanden sind, fülle die Niveaus mit leeren Strings.
  - Versuche eine klare quantitative Steigerung zwischen den Niveaus zu formulieren, wenn der Wissenskontext dies zulässt
    (z.B. Prozentwerte, Zertifizierungslabels, konkrete Schwellenwerte nach KBOB/SNBS).
  - Niveaus nicht erfinden, um Felder zu füllen.
  - Bette Faktreferenzen als (FAKT XY) direkt im Fliesstext jedes Niveaus ein, sobald du dich auf einen konkreten Fakt stützt.
    Beispiel: «...entspricht 100 % der möglichen Punkte gemäss FAKT 12.»

Antworte ausschliesslich mit einem JSON-Objekt. Kein Text davor oder danach.
Format:
{
  "ambitionsniveauBasis": "...",
  "ambitionsniveauGutePraxis": "...",
  "ambitionsniveauVorbild": "..."
}"""
        user = (
            f"Kriterium: {criterion['ausschreibungskriterium']}\n"
            f"Kategorie: {criterion['kategorieKriterium']}"
        )
        return system, user

    # ── Level 2: score an Ambitionsniveau triplet ────────────────────────────

    @staticmethod
    def l2_evaluate(criterion: dict, triplet: dict) -> tuple[str, str]:
        system = """Du bist ein strenger Gutachter für Schweizer Ausschreibungskriterien. Bewerte das folgende Ambitionsniveau-Triplet auf einer Skala von 1 bis 10.

**HARTES AUSSCHLUSSKRITERIUM**: Enthält irgendein Niveau eine konkrete Angabe (Prozentwert, Label, Schwellenwert, Zertifizierung), die sich NICHT aus dem Wissenskontext ableiten lässt, vergib maximal 3 Punkte.

Zitat-Prüfung (PFLICHT vor der Bewertung):
Die Niveaus enthalten möglicherweise inline-Quellenangaben im Format (FAKT XY) oder (gemäss FAKT XY).
Gehe für jede solche Referenz wie folgt vor:
  1. Suche [FAKT XY] im bereitgestellten Wissenskontext.
  2. Lies die Aussage unmittelbar vor der Referenz.
  3. Prüfe, ob diese Aussage inhaltlich durch den Fakt gedeckt ist — nicht nur thematisch verwandt, sondern konkret belegbar.
  4. Ist der Fakt nicht auffindbar, deckt er die Aussage nicht, oder wird er missrepräsentiert → vergib 0 Punkte für Verankerung.

Bewertungsmassstäbe (Gesamtpunkte 1–10):

  1. Verankerung im Wissenskontext (0–7 Pkt) — DOMINANTER FAKTOR:
     - 0 Pkt: Keine Verankerung; alle Angaben erfunden.
     - 1–2 Pkt: Höchstens ein Niveau schwach verankert.
     - 3–4 Pkt: Einige Niveaus verankert, wichtige Aussagen nicht belegbar.
     - 5–6 Pkt: Die meisten Niveaus verankert; kleinere nicht belegte Details.
     - 7 Pkt: Alle drei Niveaus präzise durch Fakten gedeckt.

  2. Messbare Stufung (0–3 Pkt):
     - 0 Pkt: Niveaus vage oder nicht klar unterscheidbar.
     - 1 Pkt: Qualitative Steigerung erkennbar, keine konkreten Messgrössen.
     - 2 Pkt: Klare Steigerung mit teilweise konkreten Werten.
     - 3 Pkt: Alle drei Niveaus zeigen messbare, progressive Steigerung.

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

    # ── Level 3: cluster ALL criteria into N Handlungsfelder ─────────────────

    @staticmethod
    def l3_generate_grouped(sector: str, criteria: list[dict], n_hfs: int) -> str:
        criteria_text = ""
        for k in criteria:
            criteria_text += (
                f"  {k['kriteriumId']} [{k['kategorieKriterium']}]: "
                f"{k['ausschreibungskriterium']}…\n"
            )

        return f"""Du bist ein Experte für nachhaltige öffentliche Beschaffung in der Schweiz.

Sektor: {sector}

Dir liegen {len(criteria)} Ausschreibungskriterien vor. Gruppiere sie in genau {n_hfs} thematisch kohärente Handlungsfelder basierend auf semantischer Ähnlichkeit.

Kriterien:
{criteria_text}

Regeln:
  - Jedes Kriterium muss genau einem Handlungsfeld zugeordnet werden — verwende die exakte kriteriumId.
  - Kriterien mit ähnlichem Thema oder gleichen Nachhaltigkeitsaspekten gehören in dasselbe Handlungsfeld.
  - Die Handlungsfelder sollen sich thematisch klar voneinander unterscheiden (keine Überschneidungen).
  - Jedes Handlungsfeld braucht einen prägnanten Namen (max. 5 Wörter) und eine einzeilige Beschreibung.

Antworte ausschliesslich mit einem JSON-Array. Kein Text davor oder danach.
Format:
[
  {{
    "name": "...",
    "beschreibung": "...",
    "kriterium_ids": ["K-001", "K-005", ...]
  }},
  ...
]"""

    # ── Level 3: score a full grouping ───────────────────────────────────────

    @staticmethod
    def l3_evaluate_grouped(sector: str, grouping: list[dict],
                            criteria_lookup: dict[str, dict]) -> str:
        grouping_text = ""
        for hf in grouping:
            grouping_text += f"\n**{hf['name']}** — {hf.get('beschreibung', '')}\n"
            for kid in hf.get("kriterium_ids", []):
                k = criteria_lookup.get(kid, {})
                grouping_text += (
                    f"  {kid} [{k.get('kategorieKriterium', '?')}]: "
                    f"{k.get('ausschreibungskriterium', '')[:150]}…\n"
                )

        return f"""Du bewertest eine Gruppierung von Ausschreibungskriterien in Handlungsfelder für den Sektor "{sector}".

Gruppierung:
{grouping_text}

Bewertungsdimensionen (Gesamtpunkte 1–10):

  1. Intra-Gruppen-Kohärenz (0–6 Pkt) — DOMINANTER FAKTOR:
     - 0 Pkt: Kriterien innerhalb eines Handlungsfeldes haben keinen erkennbaren thematischen Zusammenhang.
     - 2 Pkt: Schwacher Zusammenhang; viele Kriterien passen nicht gut zu ihrer Gruppe.
     - 4 Pkt: Die meisten Kriterien sind kohärent; einzelne Ausreisser.
     - 6 Pkt: Alle Kriterien innerhalb jedes Handlungsfeldes sind klar thematisch verwandt.

  2. Inter-Gruppen-Trennschärfe (0–4 Pkt):
     - 0 Pkt: Handlungsfelder überlappen stark; viele Kriterien könnten in mehrere Felder passen.
     - 2 Pkt: Teilweise unterscheidbar; einige inhaltliche Überschneidungen.
     - 4 Pkt: Handlungsfelder klar voneinander abgegrenzt; kaum Überschneidungen.

Benenne konkret, welche Kriterien schlecht zu ihrer Gruppe passen oder besser in eine andere Gruppe gehören würden.
Schliesse mit genau dieser Zeile ab: "Gesamtbewertung: {{n}}/10" (wobei {{n}} eine ganze Zahl ist)."""


# ---------------------------------------------------------------------------
# Empty-result fallbacks for failed LLM generations
# ---------------------------------------------------------------------------

_EMPTY_TRIPLET: dict[str, str] = {
    "ambitionsniveauBasis": "",
    "ambitionsniveauGutePraxis": "",
    "ambitionsniveauVorbild": "",
}


# ---------------------------------------------------------------------------
# L1 scoring + exploit/explore/stop helpers
# ---------------------------------------------------------------------------

async def _score_criterion(criterion: dict, knowledge_context: str) -> float:
    sys_p, usr_p = _PromptBuilder.l1_evaluate_criterion(criterion)
    text = await _llm(usr_p, system=sys_p, cached_context=knowledge_context)
    return _extract_score(text)


async def _classify_l1_criteria(state: RToTState, n_keep: int) -> None:
    """Score all criteria in state, classify EXPLOIT/EXPLORE/STOP, keep top n_keep."""
    exploit_t = resolve("rtot_exploit_threshold", TOT_EXPLOIT_THRESHOLD)
    explore_t  = resolve("rtot_explore_threshold",  TOT_EXPLORE_THRESHOLD)

    scores = await asyncio.gather(
        *[asyncio.create_task(_score_criterion(k, state.knowledge_context)) for k in state.criteria],
        return_exceptions=True,
    )
    for criterion, score in zip(state.criteria, scores):
        s = 0.0 if isinstance(score, Exception) else float(score)
        criterion["_l1_score"] = s
        criterion["_mode"] = classify_mode(s, exploit_t, explore_t)

    # All non-STOP criteria sorted by score descending; cap at n_keep
    surviving = sorted(
        [k for k in state.criteria if k["_mode"] != CriterionMode.STOP],
        key=lambda k: k["_l1_score"],
        reverse=True,
    )
    kept = surviving[:n_keep]
    discarded = surviving[n_keep:] + [k for k in state.criteria if k["_mode"] == CriterionMode.STOP]

    state.criteria = kept
    state.l1_stopped_criteria = discarded

    n_exploit = sum(1 for k in kept if k["_mode"] == CriterionMode.EXPLOIT)
    n_explore  = sum(1 for k in kept if k["_mode"] == CriterionMode.EXPLORE)
    logger.info(
        "RToT L1 classify: kept=%d (exploit=%d, explore=%d), stopped=%d",
        len(kept), n_exploit, n_explore, len(discarded),
    )
    emit_sse(
        "progress",
        f"RToT L1: {len(kept)} criteria kept (exploit={n_exploit}, explore={n_explore}, stopped={len(discarded)})",
        step="generation",
    )


def _classify_l2_criteria(state: RToTState, exploit_t: float, explore_t: float) -> None:
    """Re-classify criteria by ambition score; partition into surviving/stopped."""
    stopped, surviving = [], []
    for k in state.criteria:
        score = float(k.get("_ambition_score") or 0.0)
        mode = classify_mode(score, exploit_t, explore_t)
        k["_mode"] = mode
        (stopped if mode == CriterionMode.STOP else surviving).append(k)

    state.stopped_criteria = stopped
    state.criteria = surviving

    n_exploit = sum(1 for k in surviving if k["_mode"] == CriterionMode.EXPLOIT)
    n_explore  = sum(1 for k in surviving if k["_mode"] == CriterionMode.EXPLORE)
    logger.info(
        "RToT L2 classify: kept=%d (exploit=%d, explore=%d), stopped=%d",
        len(surviving), n_exploit, n_explore, len(stopped),
    )
    emit_sse(
        "progress",
        f"RToT L2: {len(surviving)} criteria into L3 "
        f"(exploit={n_exploit}, explore={n_explore}, stopped={len(stopped)})",
        step="generation",
    )


def _get_group_mode(group: list[dict]) -> CriterionMode:
    if any(k.get("_mode") == CriterionMode.EXPLOIT for k in group):
        return CriterionMode.EXPLOIT
    return CriterionMode.EXPLORE


# ---------------------------------------------------------------------------
# Level 1 — Ausschreibungskriterien
# ---------------------------------------------------------------------------

async def _run_level1(
        state_proto: RToTState,
        n_kriterien: int,
        k_candidates: int,
        n_votes: int,
        beam_width: int,
) -> tuple[list[RToTState], _L1CandidatesInfo]:
    n_generate = math.ceil(n_kriterien * RTOT_L1_OVERSAMPLE_FACTOR)
    logger.info(
        "RToT L1: generating %d criterion-set candidates (each with %d criteria, will keep %d after scoring)",
        k_candidates, n_generate, n_kriterien,
    )
    emit_sse(
        "progress",
        f"RToT L1: Generating {k_candidates} Kriterien candidate sets ({n_generate} criteria each, filter to {n_kriterien})…",
        step="generation",
    )

    system, user = _PromptBuilder.l1_generate(state_proto.sector, n_generate)
    raw_sets = await _llm_parallel(user, k_candidates, system=system, cached_context=state_proto.knowledge_context)

    candidate_sets: list[list[dict]] = []
    for raw in raw_sets:
        try:
            parsed = _parse_json(raw, caller="reverse-tot-bfs")
        except (json.JSONDecodeError, LLMParsingError) as exc:
            logger.warning("RToT L1: could not parse criterion set — assigning score 0: %s", exc)
            candidate_sets.append([])
            continue
        if isinstance(parsed, dict):
            for key in ("kriterien", "criteria", "ausschreibungskriterien"):
                if isinstance(parsed.get(key), list):
                    parsed = parsed[key]
                    break
        if not (
            isinstance(parsed, list)
            and parsed
            and all(
                isinstance(k, dict)
                and "kategorieKriterium" in k
                and "ausschreibungskriterium" in k
                for k in parsed
            )
        ):
            logger.warning(
                "RToT L1: candidate set has wrong shape (head=%r) — assigning score 0",
                str(parsed)[:160],
            )
            candidate_sets.append([])
            continue
        candidate_sets.append(parsed)

    valid_indices = [i for i, s in enumerate(candidate_sets) if s]
    if not valid_indices:
        raise LLMParsingError("RToT L1: no valid criterion sets were generated")

    # ── Vote ──────────────────────────────────────────────────────────────────
    vote_counts = [0] * len(candidate_sets)

    if len(valid_indices) > 1:
        valid_sets = [candidate_sets[i] for i in valid_indices]
        emit_sse(
            "progress",
            f"RToT L1: Voting on {len(valid_sets)} candidate sets ({n_votes} votes in parallel)…",
            step="generation",
        )
        v_system, v_user = _PromptBuilder.l1_evaluate(state_proto.sector, valid_sets)
        vote_results = await asyncio.gather(
            *[asyncio.create_task(_llm(v_user, system=v_system, cached_context=state_proto.knowledge_context)) for _ in range(n_votes)],
            return_exceptions=True,
        )
        for vote_result in vote_results:
            if isinstance(vote_result, Exception):
                logger.warning("RToT L1: vote call failed — skipping")
                continue
            idx_in_valid = _extract_best_set(vote_result)
            if 0 <= idx_in_valid < len(valid_indices):
                vote_counts[valid_indices[idx_in_valid]] += 1
    else:
        vote_counts[valid_indices[0]] = n_votes

    ranked_indices = sorted(
        valid_indices, key=lambda i: vote_counts[i], reverse=True
    )
    beam: list[RToTState] = []

    for idx in ranked_indices[:beam_width]:
        criterion_set = list(candidate_sets[idx])
        child = RToTState(
            sector=state_proto.sector,
            knowledge_context=state_proto.knowledge_context,
            criteria=criterion_set,
            score=vote_counts[idx] / max(1, n_votes),
            parent=state_proto,
            fact_store=state_proto.fact_store,
        )
        beam.append(child)
        logger.info(
            "RToT L1: beam candidate idx=%d votes=%d/%d criteria=%d",
            idx, vote_counts[idx], n_votes, len(criterion_set),
        )

    emit_sse(
        "progress",
        f"RToT L1: {len(beam)} criterion sets in beam, scoring criteria…",
        step="generation",
    )

    # Score, classify, and filter each beam state from n_generate → n_kriterien
    await asyncio.gather(
        *[asyncio.create_task(_classify_l1_criteria(state, n_kriterien)) for state in beam],
        return_exceptions=True,
    )

    # Assign sequential kriteriumIds after filtering
    for state in beam:
        for i, k in enumerate(state.criteria, start=1):
            k["kriteriumId"] = f"K-{i:03d}"

    all_candidates_info: _L1CandidatesInfo = [
        (candidate_sets[idx], vote_counts[idx]) for idx in ranked_indices
    ]
    return beam, all_candidates_info


# ---------------------------------------------------------------------------
# Level 2 — Ambitionsniveaus
# ---------------------------------------------------------------------------

async def _generate_and_score_triplet(
        criterion: dict, knowledge_context: str,
) -> tuple[float, dict]:
    g_system, g_user = _PromptBuilder.l2_generate(criterion)
    raw = await _llm(g_user, system=g_system, cached_context=knowledge_context)
    try:
        triplet = _parse_json(raw, caller="reverse-tot-bfs")
    except (json.JSONDecodeError, LLMParsingError) as exc:
        logger.warning(
            "RToT L2: triplet JSON parse failed for criterion %s: %s",
            criterion.get("kriteriumId"), exc,
        )
        return 0.0, dict(_EMPTY_TRIPLET)

    e_system, e_user = _PromptBuilder.l2_evaluate(criterion, triplet)
    eval_text = await _llm(e_user, system=e_system, cached_context=knowledge_context)
    score = _extract_score(eval_text)
    return score, triplet


async def _run_level2_for_kriterium(
        criterion: dict,
        knowledge_context: str,
        k_ambition: int,
        fact_store: FactStore | None = None,
) -> tuple[dict, float | None]:
    """Generate and score ambitionsniveau triplets; return the best.

    EXPLOIT criteria (high L1 score) use the full k_ambition budget.
    EXPLORE criteria (medium L1 score) use k=1 but still score — the score is
    needed for the L2→L3 classification boundary.
    """
    effective_wk = (
        fact_store.subset(criterion.get("fact_ids"))
        if fact_store is not None
        else knowledge_context
    )

    l1_mode = criterion.get("_mode", CriterionMode.EXPLOIT)
    effective_k = k_ambition if l1_mode == CriterionMode.EXPLOIT else 1

    if effective_k == 1:
        score, triplet = await _generate_and_score_triplet(criterion, effective_wk)
        score_out = score if score > 0 else 0.0
        criterion["_all_triplets"] = [{"score": score_out, "triplet": triplet, "selected": True}]
        return triplet, score_out

    scored_results = await asyncio.gather(
        *[
            asyncio.create_task(_generate_and_score_triplet(criterion, effective_wk))
            for _ in range(effective_k)
        ],
        return_exceptions=True,
    )

    candidates = [
        {"score": s, "triplet": t, "selected": False}
        for result in scored_results
        if not isinstance(result, Exception)
        for s, t in [result]
    ]

    valid = [c for c in candidates if c["score"] > 0]

    if valid:
        valid.sort(key=lambda c: c["score"], reverse=True)
        valid[0]["selected"] = True
        criterion["_all_triplets"] = candidates
        return valid[0]["triplet"], valid[0]["score"]

    logger.warning(
        "RToT L2: all %d candidates scored 0 for criterion %s — returning empty triplet",
        effective_k, criterion.get("kriteriumId"),
    )
    criterion["_all_triplets"] = candidates
    return dict(_EMPTY_TRIPLET), 0.0


async def _run_level2(state: RToTState, k_ambition: int) -> list[dict]:
    emit_sse(
        "progress",
        f"RToT L2: Generating ambition levels for {len(state.criteria)} criteria in parallel…",
        step="generation",
    )

    results = await asyncio.gather(
        *[
            asyncio.create_task(
                _run_level2_for_kriterium(
                    k, state.knowledge_context, k_ambition,
                    fact_store=state.fact_store,
                )
            )
            for k in state.criteria
        ],
        return_exceptions=True,
    )

    for criterion, result in zip(state.criteria, results):
        if isinstance(result, Exception):
            logger.warning(
                "RToT L2: triplet failed for criterion %s: %s",
                criterion.get("kriteriumId"), result,
            )
            criterion.update(_EMPTY_TRIPLET)
            criterion["_ambition_score"] = None
        else:
            triplet, amb_score = result
            criterion.update(triplet)
            criterion["_ambition_score"] = amb_score

    exploit_t = resolve("rtot_exploit_threshold", TOT_EXPLOIT_THRESHOLD)
    explore_t  = resolve("rtot_explore_threshold",  TOT_EXPLORE_THRESHOLD)
    _classify_l2_criteria(state, exploit_t, explore_t)

    emit_sse(
        "progress",
        f"RToT L2: Ambition levels complete, {len(state.criteria)} criteria survive into L3",
        step="generation",
    )
    return state.criteria


async def _run_level2_beam(beam: list[RToTState], k_ambition: int) -> list[RToTState]:
    emit_sse(
        "progress",
        f"RToT L2: Running {len(beam)} beam states in parallel…",
        step="generation",
    )
    results = await asyncio.gather(
        *[asyncio.create_task(_run_level2(state, k_ambition)) for state in beam],
        return_exceptions=True,
    )

    surviving: list[RToTState] = []
    for i, (state, result) in enumerate(zip(beam, results)):
        if isinstance(result, Exception):
            logger.warning(
                "RToT L2: beam state %d failed entirely — dropping: %s", i, result,
            )
            continue
        surviving.append(state)

    if not surviving:
        raise LLMParsingError("RToT L2: all beam states failed")

    logger.info("RToT L2: beam after pruning: %d/%d states kept", len(surviving), len(beam))
    return surviving


# ---------------------------------------------------------------------------
# Level 3 — Handlungsfelder
# ---------------------------------------------------------------------------

async def _score_grouping(
        sector: str,
        grouping: list[dict],
        criteria_lookup: dict[str, dict],
) -> float:
    eval_prompt = _PromptBuilder.l3_evaluate_grouped(sector, grouping, criteria_lookup)
    text = await _llm(eval_prompt)
    return _extract_score(text)


async def _run_level3(
        state: RToTState,
        k_hf_candidates: int,
        hf_group_size: int = 5,
) -> None:
    """Cluster all criteria into N Handlungsfelder.

    Generates k_hf_candidates complete grouping proposals in parallel (each
    proposal assigns every criterion to exactly one HF); scores each with
    l3_evaluate_grouped and keeps the highest-scoring result.
    hf_group_size determines target N = ceil(len(criteria) / hf_group_size).
    """
    n_hfs = math.ceil(len(state.criteria) / hf_group_size)
    criteria_lookup = {k["kriteriumId"]: k for k in state.criteria}

    emit_sse(
        "progress",
        f"RToT L3: Generating {k_hf_candidates} grouping proposals "
        f"(target {n_hfs} HFs) in parallel…",
        step="generation",
    )

    gen_prompt = _PromptBuilder.l3_generate_grouped(state.sector, state.criteria, n_hfs)
    raw_groupings = await _llm_parallel(gen_prompt, k_hf_candidates)

    valid_groupings: list[list[dict]] = []
    n_parse_failed = 0
    for raw in raw_groupings:
        try:
            valid_groupings.append(_parse_json(raw, caller="reverse-tot-bfs-l3"))
        except (json.JSONDecodeError, LLMParsingError):
            n_parse_failed += 1
            logger.warning("RToT L3: failed to parse grouping proposal — recording as score 0")

    if not valid_groupings:
        raise LLMParsingError("RToT L3: no valid grouping proposals produced")

    best_score: float | None = None
    scores: list[float | None] = [None] * len(valid_groupings)
    if len(valid_groupings) > 1:
        score_results = await asyncio.gather(
            *[
                asyncio.create_task(_score_grouping(state.sector, g, criteria_lookup))
                for g in valid_groupings
            ],
            return_exceptions=True,
        )
        scores = [0.0 if isinstance(r, Exception) else float(r) for r in score_results]
        best_idx = int(max(range(len(scores)), key=lambda i: scores[i]))  # type: ignore[arg-type]
        best_grouping = valid_groupings[best_idx]
        best_score = scores[best_idx]
        logger.info(
            "RToT L3: best grouping score=%.1f/10 (from %d proposals)",
            best_score, len(valid_groupings),
        )
    else:
        best_grouping = valid_groupings[0]

    state.l3_grouping_proposals = [
        {"grouping": g, "score": scores[i], "selected": g is best_grouping}
        for i, g in enumerate(valid_groupings)
    ]
    # Surface parse-failed proposals as score-0 entries so the visualization
    # matches the L1 pattern (failed branch = scored 0, never selected).
    for _ in range(n_parse_failed):
        state.l3_grouping_proposals.append({"grouping": [], "score": 0.0, "selected": False})

    hf_registry: dict[str, dict] = {}
    hf_counter = 1
    assigned_ids: set[str] = set()

    for hf_def in best_grouping:
        hf_id = f"HF-{hf_counter:03d}"
        hf_counter += 1
        name = hf_def.get("name") or "Unbekanntes Handlungsfeld"
        hf_registry[hf_id] = {
            "handlungsfeldId": hf_id,
            "name": name,
            "beschreibung": hf_def.get("beschreibung", ""),
        }
        group = [
            criteria_lookup[kid]
            for kid in hf_def.get("kriterium_ids", [])
            if kid in criteria_lookup
        ]
        group_mode = _get_group_mode(group) if group else CriterionMode.EXPLORE
        for k in group:
            k["handlungsfeldId"] = hf_id
            k["_group_mode"] = group_mode
            k["_hf_score"] = best_score
            assigned_ids.add(k["kriteriumId"])

    unassigned = [k for k in state.criteria if k["kriteriumId"] not in assigned_ids]
    if unassigned:
        fallback_id = f"HF-{hf_counter:03d}"
        hf_registry[fallback_id] = {
            "handlungsfeldId": fallback_id,
            "name": "Sonstige",
            "beschreibung": "",
        }
        for k in unassigned:
            k["handlungsfeldId"] = fallback_id
            k["_group_mode"] = CriterionMode.EXPLORE
        logger.warning(
            "RToT L3: %d criteria not assigned by model — placed in fallback HF %s",
            len(unassigned), fallback_id,
        )

    state.focus_areas = list(hf_registry.values())

    logger.info(
        "RToT L3: %d criteria grouped into %d Handlungsfelder (best of %d proposals)",
        len(state.criteria), len(state.focus_areas), len(valid_groupings),
    )
    emit_sse(
        "progress",
        f"RToT L3: {len(state.focus_areas)} Handlungsfelder inferred "
        f"(best of {len(valid_groupings)} proposals)",
        step="generation",
    )


async def _run_level3_beam(
        beam: list[RToTState], k_hf_candidates: int, hf_group_size: int,
) -> list[RToTState]:
    emit_sse(
        "progress",
        f"RToT L3: Running {len(beam)} beam states in parallel…",
        step="generation",
    )
    results = await asyncio.gather(
        *[
            asyncio.create_task(_run_level3(state, k_hf_candidates, hf_group_size))
            for state in beam
        ],
        return_exceptions=True,
    )

    surviving: list[RToTState] = []
    for i, (state, result) in enumerate(zip(beam, results)):
        if isinstance(result, Exception):
            logger.warning(
                "RToT L3: beam state %d failed entirely — dropping: %s", i, result,
            )
            continue
        if not state.focus_areas:
            logger.warning(
                "RToT L3: beam state %d produced no Handlungsfelder — dropping", i,
            )
            continue
        surviving.append(state)

    if not surviving:
        raise LLMParsingError("RToT L3: all beam states failed")

    logger.info("RToT L3: beam after pruning: %d/%d states kept", len(surviving), len(beam))
    return surviving


# ---------------------------------------------------------------------------
# Final assembly
# ---------------------------------------------------------------------------

def _assemble_json(state: RToTState) -> list[dict]:
    hf_by_id = {hf["handlungsfeldId"]: hf for hf in state.focus_areas}
    result = []
    for criterion in state.criteria:
        hf_id = criterion.get("handlungsfeldId", "HF-001")
        hf = hf_by_id.get(hf_id, {"name": ""})
        entry = {
            "handlungsfeldId": hf_id,
            "handlungsfeld": hf.get("name", ""),
            "kriteriumId": criterion["kriteriumId"],
            "kategorieKriterium": criterion["kategorieKriterium"],
            "ausschreibungskriterium": criterion["ausschreibungskriterium"],
            "ambitionsniveauBasis": criterion.get("ambitionsniveauBasis", ""),
            "ambitionsniveauGutePraxis": criterion.get("ambitionsniveauGutePraxis", ""),
            "ambitionsniveauVorbild": criterion.get("ambitionsniveauVorbild", ""),
            "fact_ids": criterion.get("fact_ids", []),
        }
        result.append(entry)
    return result


# ---------------------------------------------------------------------------
# Tree visualization
# ---------------------------------------------------------------------------

def _build_tree_visualization(
        l1_candidates_info: _L1CandidatesInfo,
        beam: list[RToTState],
        n_votes: int,
        k_hf: int,
) -> str:
    SEP = "=" * 60
    lines: list[str] = [SEP, "Reverse-ToT BFS TREE VISUALIZATION", SEP, ""]

    # ── Level 1 ───────────────────────────────────────────────────────────────
    lines.append(
        f"=== LEVEL 1: Ausschreibungskriterien ({len(l1_candidates_info)} candidates, {n_votes} votes) ==="
    )
    lines.append("")

    beam_criterion_sets = [
        frozenset(k.get("ausschreibungskriterium", "")[:80] for k in state.criteria)
        for state in beam
    ]

    for rank, (criterion_set, votes) in enumerate(l1_candidates_info, start=1):
        candidate_repr = frozenset(k.get("ausschreibungskriterium", "")[:80] for k in criterion_set)
        beam_marker = " *BEAM*" if candidate_repr in beam_criterion_sets else ""
        lines.append(f"  Candidate {rank} [votes: {votes}/{n_votes}]{beam_marker}")
        for k in criterion_set:
            lines.append(
                f"    [{k.get('kategorieKriterium', '?')}] "
                f"{k.get('ausschreibungskriterium', '')[:100]}…"
            )
    lines.append("")

    # ── Level 2 ───────────────────────────────────────────────────────────────
    lines.append("=== LEVEL 2: Ambitionsniveaus + L2→L3 Classification ===")
    lines.append("")

    for state_idx, state in enumerate(beam):
        n_l1_stopped = len(getattr(state, "l1_stopped_criteria", []))
        n_l2_stopped = len(getattr(state, "stopped_criteria", []))
        lines.append(
            f"  Beam State {state_idx} ({len(state.criteria)} surviving, "
            f"L1-filtered={n_l1_stopped}, L2-stopped={n_l2_stopped})"
        )
        for k in state.criteria:
            amb  = k.get("_ambition_score")
            l1s  = k.get("_l1_score")
            mode = k.get("_mode", "?")
            mode_str = f"[{mode.value.upper() if hasattr(mode, 'value') else str(mode).upper()}]"
            amb_str = "n/a" if amb is None else f"{amb:.1f}/10"
            l1_str  = "" if l1s is None else f" L1:{l1s:.1f}"
            lines.append(f"    {k['kriteriumId']} {mode_str}{l1_str} [ambition: {amb_str}]")
            lines.append(f"      Basis:       {k.get('ambitionsniveauBasis') or '[leer]'}")
            lines.append(f"      Gute Praxis: {k.get('ambitionsniveauGutePraxis') or '[leer]'}")
            lines.append(f"      Vorbild:     {k.get('ambitionsniveauVorbild') or '[leer]'}")
        for k in getattr(state, "stopped_criteria", []):
            amb = k.get("_ambition_score", 0.0)
            lines.append(f"    [L2-STOP] ambition:{amb:.1f} {k.get('ausschreibungskriterium', '')[:80]}…")
        for k in getattr(state, "l1_stopped_criteria", []):
            l1s = k.get("_l1_score", 0.0)
            lines.append(f"    [L1-STOP] L1:{l1s:.1f} {k.get('ausschreibungskriterium', '')[:80]}…")
        lines.append("")

    # ── Level 3 ───────────────────────────────────────────────────────────────
    lines.append(f"=== LEVEL 3: Handlungsfelder ({k_hf} candidates per group) ===")
    lines.append("")

    for state_idx, state in enumerate(beam):
        lines.append(
            f"  Beam State {state_idx}: {len(state.focus_areas)} Handlungsfelder inferred"
        )
        for hf in state.focus_areas:
            criteria_in_hf = [
                k for k in state.criteria if k.get("handlungsfeldId") == hf["handlungsfeldId"]
            ]
            group_mode = criteria_in_hf[0].get("_group_mode", "?") if criteria_in_hf else "?"
            mode_str = f"[{group_mode.value.upper() if hasattr(group_mode, 'value') else str(group_mode).upper()}]"
            lines.append(f'    {hf["handlungsfeldId"]} {mode_str} "{hf["name"]}" — {hf["beschreibung"]}')
            for k in criteria_in_hf:
                hf_score = k.get("_hf_score")
                score_str = "n/a" if hf_score is None else f"{hf_score:.1f}/10"
                lines.append(f"      {k['kriteriumId']} [hf_score: {score_str}]")
        lines.append("")

    # ── Footer ────────────────────────────────────────────────────────────────
    lines.append(SEP)
    lines.append(f"Best state: Beam State 0 (L1 score: {beam[0].score:.1f})")
    lines.append(SEP)

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Async entry point
# ---------------------------------------------------------------------------

async def _generate_async(
        prompt: str,
        sector: str | None = None,
        chunks: list[RagChunk] | None = None,
        web_raw: WebSearchRawResponse | None = None,
        verified: list[VerificationResult] | None = None,
        run_dir: Path | None = None,
) -> str:

    if chunks is not None:
        fact_store = _build_fact_store_from_chunks(chunks, web_raw)
    elif verified is not None:
        fact_store = _build_fact_store_from_verified(verified)
    else:
        raise ValueError("Reverse-ToT-BFS generator requires either chunks or verified pairs")

    knowledge_context = fact_store.full

    k_candidates  = resolve("rtot_k_kriterien_candidates", RTOT_K_KRITERIEN_CANDIDATES)
    n_per_set     = resolve("rtot_n_kriterien_per_set",    RTOT_N_KRITERIEN_PER_SET)
    n_votes       = resolve("rtot_n_votes_kriterien",      RTOT_N_VOTES_KRITERIEN)
    k_amb         = resolve("rtot_k_ambition",             RTOT_K_AMBITION)
    k_hf          = resolve("rtot_k_hf_candidates",        RTOT_K_HF_CANDIDATES)
    beam_width    = resolve("rtot_beam_width",              RTOT_BEAM_WIDTH)
    dep_ctx       = resolve("rtot_dependent_context",       RTOT_DEPENDENT_CONTEXT)
    hf_group_size = resolve("rtot_hf_group_size",           RTOT_HF_GROUP_SIZE)

    state_proto = RToTState(
        sector=sector or prompt,
        knowledge_context=knowledge_context,
        fact_store=fact_store if dep_ctx else None,
    )

    logger.info(
        "Reverse-ToT-BFS: sektor=%s, k_cand=%d, n_per_set=%d, n_votes=%d, "
        "k_amb=%d, k_hf=%d, beam_width=%d, hf_group_size=%d",
        sector, k_candidates, n_per_set, n_votes, k_amb, k_hf, beam_width, hf_group_size,
    )
    emit_sse("progress", "Starting Reverse Tree of Thoughts (BFS) generation…", step="generation")

    # ── L1: generate + vote on criterion sets ─────────────────────────────────
    beam, l1_candidates_info = await _run_level1(
        state_proto,
        n_kriterien=n_per_set,
        k_candidates=k_candidates,
        n_votes=n_votes,
        beam_width=beam_width,
    )

    # ── L2: generate + score ambitionsniveaus (per criterion, fact-filtered) ──
    beam = await _run_level2_beam(beam, k_ambition=k_amb)

    # ── L3: infer handlungsfelder (grouped criteria, same facts as L1) ────────
    beam = await _run_level3_beam(beam, k_hf_candidates=k_hf, hf_group_size=hf_group_size)

    best_state = beam[0]
    logger.info(
        "Reverse-ToT-BFS: best beam state score=%.2f, %d criteria, %d HFs",
        best_state.score, len(best_state.criteria), len(best_state.focus_areas),
    )

    if run_dir is not None:
        try:
            tree_text = _build_tree_visualization(l1_candidates_info, beam, n_votes, k_hf)
            tree_file = run_dir / "generator_reverse_tot_bfs_tree.txt"
            tree_file.write_text(tree_text, encoding="utf-8")
            logger.info("Reverse-ToT-BFS: tree visualization written to %s", tree_file)
        except Exception as e:
            logger.warning("Reverse-ToT-BFS: text tree visualization failed (%s) — continuing", e)
        try:
            html_file = run_dir / "generator_reverse_tot_bfs_tree.html"
            html_file.write_text(
                build_reverse_tot_tree_html(l1_candidates_info, beam, n_votes, k_hf),
                encoding="utf-8",
            )
            logger.info("Reverse-ToT-BFS: HTML tree visualization written to %s", html_file)
        except Exception as e:
            logger.warning("Reverse-ToT-BFS: HTML tree visualization failed (%s) — continuing", e)

    # Strip internal scoring keys before assembly
    for k in best_state.criteria:
        k.pop("_score", None)
        k.pop("_ambition_score", None)
        k.pop("_hf_name", None)
        k.pop("_hf_beschreibung", None)
        k.pop("_hf_score", None)
        k.pop("_mode", None)
        k.pop("_l1_score", None)
        k.pop("_group_mode", None)

    rows = _assemble_json(best_state)

    rows = _inject_sources(rows, fact_store)
    rows = _filter_unsourced(rows, log_prefix="Reverse-ToT-BFS")

    if run_dir is not None:
        prompt_file = run_dir / "generator_reverse_tot_bfs_prompt.txt"
        prompt_file.write_text(
            f"=== WISSENSKONTEXT ===\n{knowledge_context[:500]}...\n\n"
            f"=== HYPERPARAMS ===\n"
            f"k_candidates={k_candidates}, n_per_set={n_per_set}, n_votes={n_votes}, "
            f"k_amb={k_amb}, k_hf={k_hf}, beam_width={beam_width}, hf_group_size={hf_group_size}\n\n"
            f"=== BEAM SCORES ===\n"
            + "\n".join(
                f"  state {i}: score={s.score:.2f}, "
                f"{len(s.criteria)} criteria, {len(s.focus_areas)} HFs"
                for i, s in enumerate(beam)
            )
            + f"\n\n=== RESULT ===\n{len(rows)} rows generated",
            encoding="utf-8",
        )

    logger.info("Reverse-ToT-BFS: generated %d criteria rows", len(rows))
    emit_sse("progress", f"Reverse-ToT-BFS complete: {len(rows)} criteria rows", step="generation")

    return json.dumps(rows, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Sync wrapper and BaseGenerator
# ---------------------------------------------------------------------------

def generate_json_reverse_tot_bfs(
        prompt: str,
        sector: str | None = None,
        chunks: list[RagChunk] | None = None,
        web_raw: WebSearchRawResponse | None = None,
        verified: list[VerificationResult] | None = None,
        run_dir: Path | None = None,
) -> str:
    return asyncio.run(
        _generate_async(
            prompt, sector=sector, chunks=chunks,
            web_raw=web_raw, verified=verified, run_dir=run_dir,
        )
    )


class ReverseTotBfsGenerator(_BaseGenerator):
    """Tree-of-Thought BFS generator: builds criteria bottom-up from ambition level 3 → 1."""

    def generate(self, inp: GeneratorInput) -> str:
        """Generate criteria JSON via synchronous reverse ToT-BFS search.

        Args:
            inp: GeneratorInput with either ``chunks`` or ``verified`` populated.

        Returns:
            JSON string of generated criteria rows.
        """
        if inp.chunks is None and inp.verified is None:
            raise ValueError(
                "ReverseTotBfsGenerator requires either chunks or verified pairs."
            )
        return generate_json_reverse_tot_bfs(
            prompt=inp.prompt,
            sector=inp.sector,
            chunks=inp.chunks,
            web_raw=inp.web_raw,
            verified=inp.verified,
            run_dir=inp.run_dir,
        )

    async def async_generate(self, inp: GeneratorInput) -> str:
        """Generate criteria JSON via async reverse ToT-BFS search (SSE-friendly).

        Runs the native async path so SSE progress events stay on the same
        event loop where ``set_sse_queue()`` was called.

        Args:
            inp: GeneratorInput with either ``chunks`` or ``verified`` populated.

        Returns:
            JSON string of generated criteria rows.
        """
        if inp.chunks is None and inp.verified is None:
            raise ValueError(
                "ReverseTotBfsGenerator requires either chunks or verified pairs."
            )
        return await _generate_async(
            prompt=inp.prompt,
            sector=inp.sector,
            chunks=inp.chunks,
            web_raw=inp.web_raw,
            verified=inp.verified,
            run_dir=inp.run_dir,
        )