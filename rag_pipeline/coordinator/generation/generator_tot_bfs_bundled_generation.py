"""
Tree of Thoughts (BFS) Generator — Bundled Edition.

Same three-level BFS as generator_tot_bfs.py, but LLM calls are bundled at the
Handlungsfeld level to reduce total call count by ~80 %.

Call budget comparison (defaults: n_hf=5, k_krit=5, n_per_hf=5, k_amb=2, beam=2):
  Original:  L1=6, L2=60, L3=200  →  266 total
  Bundled:   L1=6, L2=20, L3=20   →   46 total

Key differences from generator_tot_bfs.py:
  L2 — one batch scoring call per HF instead of k individual scoring calls
  L3 — one batch generate call per HF (× k_ambition for candidates) + one
       batch score call to pick best per criterion; no per-criterion calls
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path

from config import (
    TOT_EXPLOIT_THRESHOLD,
    TOT_EXPLORE_THRESHOLD,
    TOT_L1_TEMPERATURE,
    TOT_N_HANDLUNGSFELDER,
    TOT_K_HF_CANDIDATES,
    TOT_N_VOTES_HF,
    TOT_K_KRITERIEN,
    TOT_N_KRITERIEN_PER_HF,
    TOT_K_AMBITION,
    TOT_BEAM_WIDTH,
    TOT_DEPENDENT_CONTEXT,
)
from shared.run_config import resolve
from shared.schemas import RagChunk, VerificationResult, WebSearchRawResponse
from shared.logging_config import get_logger
from shared.exceptions import LLMParsingError
from shared.sse_context import emit_sse
from shared.tot_html_viz import build_bfs_tree_html
from coordinator.generation.generator_base import BaseGenerator as _BaseGenerator, GeneratorInput
from coordinator.generation.generator_tot_common import (
    CriterionMode,
    FactStore,
    _L1CandidatesInfo,
    _build_fact_store_from_chunks,
    _build_fact_store_from_verified,
    _extract_best_set,
    _filter_unsourced,
    _inject_sources,
    _llm,
    _llm_parallel,
    _parse_json,
    _score_kriterium,
    classify_mode,
)

logger = get_logger("generator-tot-bfs-bundled")


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class ToTState:
    """Accumulated state that flows top-down through the three ToT levels.
    score tracks the quality of this branch; parent links back up the tree.
    """
    sector: str
    knowledge_context: str
    original_prompt: str = ""
    focus_areas: list[dict] = field(default_factory=list)
    criteria: list[dict] = field(default_factory=list)
    stopped_criteria: list[dict] = field(default_factory=list)
    score: float = 0.0
    parent: ToTState | None = None
    fact_store: FactStore | None = field(default=None, repr=False)


# ---------------------------------------------------------------------------
# Batch-response parsers
# ---------------------------------------------------------------------------

def _parse_batch_scores(text: str, n_items: int) -> list[float]:
    """Parse ``[{"index": i, "score": s}, ...]`` → float list, 0.0 on failure."""
    try:
        data = _parse_json(text, caller="tot-bfs-bundled")
        scores = [0.0] * n_items
        for item in data:
            idx = item.get("index")
            score = item.get("score", 0)
            if isinstance(idx, int) and 0 <= idx < n_items:
                scores[idx] = float(score)
        return scores
    except Exception:
        return [0.0] * n_items


def _parse_batch_triplets(text: str, n_items: int) -> list[dict]:
    """Parse array of n triplet objects → list[dict], empty strings on failure."""
    empty = {"ambitionsniveauBasis": "", "ambitionsniveauGutePraxis": "", "ambitionsniveauVorbild": ""}
    try:
        data = _parse_json(text, caller="tot-bfs-bundled")
        if not isinstance(data, list):
            return [dict(empty) for _ in range(n_items)]
        triplets = []
        for i in range(n_items):
            if i < len(data) and isinstance(data[i], dict):
                triplets.append({
                    "ambitionsniveauBasis": data[i].get("ambitionsniveauBasis", ""),
                    "ambitionsniveauGutePraxis": data[i].get("ambitionsniveauGutePraxis", ""),
                    "ambitionsniveauVorbild": data[i].get("ambitionsniveauVorbild", ""),
                })
            else:
                triplets.append(dict(empty))
        return triplets
    except Exception:
        return [dict(empty) for _ in range(n_items)]


def _parse_batch_l3_scores(text: str, n_criteria: int, n_candidates: int) -> list[list[float]]:
    """Parse ``[{"criterion_index": i, "candidate_index": j, "score": s}, ...]``.

    Returns an n_criteria × n_candidates score matrix (0.0 on failure).
    """
    default = [[0.0] * n_candidates for _ in range(n_criteria)]
    try:
        data = _parse_json(text, caller="tot-bfs-bundled")
        scores = [[0.0] * n_candidates for _ in range(n_criteria)]
        for item in data:
            ci = item.get("criterion_index")
            bi = item.get("candidate_index")
            s = item.get("score", 0)
            if isinstance(ci, int) and isinstance(bi, int):
                if 0 <= ci < n_criteria and 0 <= bi < n_candidates:
                    scores[ci][bi] = float(s)
        return scores
    except Exception:
        return default


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

class _PromptBuilder:
    """Prompt fragments for ToT-BFS-Bundled.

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
    def l2_evaluate_batch(area: dict, criteria_list: list[dict]) -> tuple[str, str]:
        """Evaluate all k criteria for a HF in one call — returns JSON array of scores."""
        system = """Du bist ein strenger Gutachter für Schweizer Ausschreibungskriterien.

**HARTES AUSSCHLUSSKRITERIUM**: Enthält ein Kriterium irgendeine Aussage ohne direkten Faktenbeleg im Wissenskontext, vergib maximal 3 Punkte für dieses Kriterium.

Bewertungsmassstäbe (Gesamtpunkte 1–10):

  1. Faktenverankerung (0–5 Pkt) — WICHTIGSTER FAKTOR:
     - 0 Pkt: Keine Zitat-Referenzen oder Fakten decken die Aussagen nicht ab.
     - 3 Pkt: Mehrere Zitate korrekt gesetzt, aber nicht alle Kernaussagen verifizierbar.
     - 5 Pkt: Jede Kernaussage mit korrekt zitiertem Fakt belegt.

  2. Textqualität (0–2 Pkt): Mind. 3 Sätze, formelles Amtsdeutsch, konkrete Nachweismethoden.

  3. Kategoriestimmigkeit (0–2 Pkt): Kategorie und Formulierung passen zusammen.

  4. Eigenständigkeit (0–1 Pkt): Kein Duplikat, klar eigenständig.

Abkürzungen: ZK = Zuschlagskriterium | TS = Technische Spezifikation | EK = Eignungskriterium | TB = Zwingende Teilnahmebedingung

Antworte AUSSCHLIESSLICH mit einem JSON-Array. Kein Text davor oder danach. Format:
[{"index": 0, "score": 7}, {"index": 1, "score": 4}, ...]
Ein Objekt pro Kriterium, in gleicher Reihenfolge wie oben."""

        items_text = ""
        for i, c in enumerate(criteria_list):
            items_text += (
                f"\nKriterium {i} (Kategorie: {c['kategorieKriterium']}):\n"
                f"Text: {c['ausschreibungskriterium']}\n"
                f"Referenzierte Fakten: {c.get('fact_ids', [])}\n"
            )
        user = (
            f"Handlungsfeld: {area['name']} — {area['beschreibung']}\n\n"
            f"Kriterien:{items_text}"
        )
        return system, user

    # ── Level 3 ──────────────────────────────────────────────────────────────

    @staticmethod
    def l3_generate_batch(area: dict, criteria_list: list[dict]) -> tuple[str, str]:
        """Generate ambition level triplets for ALL criteria of a HF in one call."""
        system = """Du ergänzt Ausschreibungskriterien mit Ambitionsniveaus.

Regeln:
  - Falls keine Informationen im Wissenskontext vorhanden sind, fülle die Niveaus mit leeren Strings.
  - Versuche eine klare quantitative Steigerung zwischen den Niveaus zu formulieren, wenn der Wissenskontext dies zulässt
    (z.B. Prozentwerte, Zertifizierungslabels, konkrete Schwellenwerte nach KBOB/SNBS).
  - Niveaus nicht erfinden, um Felder zu füllen.
  - Bette Faktreferenzen als (FAKT XY) direkt im Fliesstext jedes Niveaus ein.

Antworte AUSSCHLIESSLICH mit einem JSON-Array, ein Objekt pro Kriterium in gleicher Reihenfolge. Kein Text davor oder danach.
Format:
[
  {"ambitionsniveauBasis": "...", "ambitionsniveauGutePraxis": "...", "ambitionsniveauVorbild": "..."},
  ...
]"""
        items_text = ""
        for i, c in enumerate(criteria_list):
            items_text += (
                f"\nKriterium {i} (Kategorie: {c['kategorieKriterium']}):\n"
                f"{c['ausschreibungskriterium']}\n"
            )
        user = (
            f"Handlungsfeld: {area['name']} — {area['beschreibung']}\n\n"
            f"Generiere für jedes der folgenden {len(criteria_list)} Kriterien die drei Ambitionsniveaus.\n\n"
            f"Kriterien:{items_text}"
        )
        return system, user

    @staticmethod
    def l3_evaluate_batch(
            area: dict,
            criteria_list: list[dict],
            candidate_batches: list[list[dict]],
    ) -> tuple[str, str]:
        """Score k_ambition candidate batches for all criteria — one call per HF."""
        n_crit = len(criteria_list)
        n_cand = len(candidate_batches)

        system = f"""Du bewertest Ambitionsniveau-Kandidaten für Schweizer Ausschreibungskriterien.

Für jedes Kriterium gibt es {n_cand} Kandidaten. Wähle den besten Kandidaten pro Kriterium.

**HARTES AUSSCHLUSSKRITERIUM**: Enthält ein Niveau eine konkrete Angabe (Prozentwert, Label, Schwellenwert), die nicht aus dem Wissenskontext ableitbar ist, vergib maximal 3 Punkte. Erfundene Zahlen sind schlimmer als leere Niveaus.

Bewertungsmassstäbe (1–10):
  1. Verankerung im Wissenskontext (dominant): Sind die Niveaus durch Fakten gedeckt?
  2. Messbare Stufung: Klare, quantitative Progression zwischen den drei Niveaus?

Antworte AUSSCHLIESSLICH mit einem JSON-Array. Kein Text davor oder danach. Format:
[{{"criterion_index": 0, "candidate_index": 1, "score": 7}}, ...]
Ein Objekt pro Kriterium."""

        items_text = ""
        for ci, crit in enumerate(criteria_list):
            items_text += (
                f"\n--- Kriterium {ci} (Kategorie: {crit['kategorieKriterium']}) ---\n"
                f"Text: {crit['ausschreibungskriterium']}\n"
            )
            for bi, batch in enumerate(candidate_batches):
                triplet = batch[ci]
                items_text += f"  Kandidat {bi}:\n"
                items_text += f"    Basis:       {triplet.get('ambitionsniveauBasis') or '[leer]'}\n"
                items_text += f"    Gute Praxis: {triplet.get('ambitionsniveauGutePraxis') or '[leer]'}\n"
                items_text += f"    Vorbild:     {triplet.get('ambitionsniveauVorbild') or '[leer]'}\n"

        user = f"Handlungsfeld: {area['name']} ({n_crit} Kriterien)\n\nKriterien und Kandidaten:{items_text}"
        return system, user


# ---------------------------------------------------------------------------
# Level 1 — Handlungsfelder (unchanged)
# ---------------------------------------------------------------------------

async def _run_level1(
        state_proto: ToTState,
        n_hf: int,
        k_candidates: int,
        n_votes: int,
        beam_width: int,
) -> tuple[list[ToTState], _L1CandidatesInfo]:
    logger.info("ToT L1: generating %d HF-set candidates in parallel", k_candidates)
    emit_sse("progress", f"ToT L1: Generating {k_candidates} Handlungsfeld candidates in parallel…", step="generation")

    system, user = _PromptBuilder.l1_generate(state_proto.sector, n_hf)
    raw_sets = await _llm_parallel(user, k_candidates, system=system, cached_context=state_proto.knowledge_context, temperature=TOT_L1_TEMPERATURE)

    candidate_sets: list[list[dict]] = []
    for raw in raw_sets:
        try:
            candidate_sets.append(_parse_json(raw, caller="tot-bfs-bundled"))
        except (json.JSONDecodeError, LLMParsingError):
            logger.warning("ToT L1: could not parse HF set — skipping")

    if not candidate_sets:
        raise LLMParsingError("ToT L1: no valid Handlungsfeld sets were generated")

    vote_counts = [0] * len(candidate_sets)

    if len(candidate_sets) > 1:
        emit_sse("progress", f"ToT L1: Voting on {len(candidate_sets)} candidate sets ({n_votes} votes in parallel)…",
                 step="generation")
        v_system, v_user = _PromptBuilder.l1_evaluate(state_proto.sector, candidate_sets)

        vote_results = await asyncio.gather(
            *[asyncio.create_task(_llm(v_user, system=v_system, cached_context=state_proto.knowledge_context)) for _ in range(n_votes)],
            return_exceptions=True,
        )
        for vote_result in vote_results:
            if isinstance(vote_result, Exception):
                logger.warning("ToT L1: vote call failed — skipping")
                continue
            idx = _extract_best_set(vote_result)
            if 0 <= idx < len(candidate_sets):
                vote_counts[idx] += 1
    else:
        vote_counts[0] = n_votes

    ranked_indices = sorted(range(len(candidate_sets)), key=lambda i: vote_counts[i], reverse=True)
    beam: list[ToTState] = []

    for idx in ranked_indices[:beam_width]:
        area_set = candidate_sets[idx]
        for i, area in enumerate(area_set, start=1):
            area["handlungsfeldId"] = f"HF-{i:03d}"

        child = ToTState(
            sector=state_proto.sector,
            knowledge_context=state_proto.knowledge_context,
            focus_areas=area_set,
            score=vote_counts[idx] / max(1, n_votes),
            parent=state_proto,
            fact_store=state_proto.fact_store,
        )
        beam.append(child)
        logger.info(
            "ToT L1: beam candidate idx=%d votes=%d/%d HFs=%d",
            idx, vote_counts[idx], n_votes, len(area_set),
        )

    emit_sse("progress", f"ToT L1: {len(beam)} Handlungsfeld sets in beam", step="generation")
    all_candidates_info: list[tuple[list[dict], int]] = [
        (candidate_sets[idx], vote_counts[idx]) for idx in ranked_indices
    ]
    return beam, all_candidates_info


# ---------------------------------------------------------------------------
# Level 2 — Ausschreibungskriterien (bundled scoring)
# ---------------------------------------------------------------------------

async def _run_level2_for_hf(
        sector: str,
        knowledge_context: str,
        area: dict,
        all_areas: list[dict],
        k_kriterien: int,
        n_per_hf: int,
        fact_store: FactStore | None = None,
        exploit_threshold: float = TOT_EXPLOIT_THRESHOLD,
        explore_threshold: float = TOT_EXPLORE_THRESHOLD,
) -> tuple[list[dict], list[dict], float]:
    area_name = area["name"]
    logger.info("ToT L2 (bundled): generating %d criteria for HF '%s'", k_kriterien, area_name)

    system, user = _PromptBuilder.l2_generate(sector, area, all_areas, k_kriterien)
    raw = await _llm(user, system=system, cached_context=knowledge_context)

    try:
        candidates = _parse_json(raw, caller="tot-bfs-bundled")
    except (json.JSONDecodeError, LLMParsingError):
        logger.warning("ToT L2: could not parse criteria for '%s' — skipping", area_name)
        return [], [], 0.0

    emit_sse("progress", f"ToT L2: Batch-scoring {len(candidates)} criteria for '{area_name}'…", step="generation")

    e_system, e_user = _PromptBuilder.l2_evaluate_batch(area, candidates)
    batch_eval_failed = False
    try:
        batch_eval_raw = await _llm(e_user, system=e_system, cached_context=knowledge_context)
        scores = _parse_batch_scores(batch_eval_raw, len(candidates))
    except Exception as exc:
        logger.warning("ToT L2: batch eval LLM call failed for '%s' (%s) — falling back to per-criterion scoring", area_name, exc)
        scores = [0.0] * len(candidates)
        batch_eval_failed = True

    if batch_eval_failed or all(s == 0.0 for s in scores):
        # Bundled batch eval either errored or returned all-zeros (parse failure
        # or the evaluator literally rated everything 0). Recover by re-scoring
        # each criterion individually — preserves the HF instead of letting
        # every criterion be classified STOP and the HF effectively dropped.
        logger.warning(
            "ToT L2: batch scoring unusable for '%s' — falling back to per-criterion scoring",
            area_name,
        )
        per_results = await asyncio.gather(
            *[asyncio.create_task(_score_kriterium(area, knowledge_context, c)) for c in candidates],
            return_exceptions=True,
        )
        scores = [
            0.0 if isinstance(r, Exception) else float(r[0])
            for r in per_results
        ]

    scored_sorted = sorted(zip(scores, candidates), key=lambda x: x[0], reverse=True)

    kept: list[dict] = []
    stopped: list[dict] = []
    for score, k in scored_sorted:
        k["_score"] = score
        if score < explore_threshold or len(kept) >= n_per_hf:
            k["_mode"] = CriterionMode.STOP
            stopped.append(k)
        else:
            k["_mode"] = classify_mode(score, exploit_threshold, explore_threshold)
            kept.append(k)

    avg_score = sum(k["_score"] for k in kept) / len(kept) if kept else 0.0

    logger.info(
        "ToT L2 (bundled): kept %d/%d criteria for '%s' (avg score %.1f, %d stopped)",
        len(kept), len(candidates), area_name, avg_score, len(stopped),
    )
    return kept, stopped, avg_score


async def _run_level2(
        state: ToTState,
        k_kriterien: int,
        n_per_hf: int,
        exploit_threshold: float = TOT_EXPLOIT_THRESHOLD,
        explore_threshold: float = TOT_EXPLORE_THRESHOLD,
) -> list[dict]:
    exploit_threshold = resolve("tot_exploit_threshold", exploit_threshold)
    explore_threshold = resolve("tot_explore_threshold", explore_threshold)
    emit_sse(
        "progress",
        f"ToT L2: Generating criteria for {len(state.focus_areas)} Handlungsfelder in parallel…",
        step="generation",
    )

    area_results = await asyncio.gather(
        *[
            asyncio.create_task(
                _run_level2_for_hf(
                    state.sector, state.knowledge_context, area, state.focus_areas,
                    k_kriterien, n_per_hf,
                    fact_store=state.fact_store,
                    exploit_threshold=exploit_threshold,
                    explore_threshold=explore_threshold,
                )
            )
            for area in state.focus_areas
        ],
        return_exceptions=True,
    )

    all_criteria: list[dict] = []
    all_scores: list[float] = []
    criterion_counter = 1

    for area, result in zip(state.focus_areas, area_results):
        if isinstance(result, Exception):
            logger.warning("ToT L2: HF '%s' failed entirely: %s", area["name"], result)
            continue

        kept, stopped, avg_score = result
        all_scores.append(avg_score)

        for k in kept:
            k["kriteriumId"] = f"K-{criterion_counter:03d}"
            k["handlungsfeldId"] = area["handlungsfeldId"]
            k["handlungsfeld"] = area["name"]
            criterion_counter += 1
        all_criteria.extend(kept)

        for k in stopped:
            k["handlungsfeldId"] = area["handlungsfeldId"]
            k["handlungsfeld"] = area["name"]
        state.stopped_criteria.extend(stopped)

    state.criteria = all_criteria
    state.score = sum(all_scores) / len(all_scores) if all_scores else 0.0

    emit_sse("progress", f"ToT L2: {len(all_criteria)} criteria selected (state score={state.score:.1f})",
             step="generation")
    return all_criteria


async def _run_level2_beam(
        beam: list[ToTState],
        k_kriterien: int,
        n_per_hf: int,
        beam_width: int,
) -> list[ToTState]:
    emit_sse("progress", f"ToT L2: Running {len(beam)} beam states in parallel…", step="generation")

    results = await asyncio.gather(
        *[asyncio.create_task(_run_level2(state, k_kriterien, n_per_hf)) for state in beam],
        return_exceptions=True,
    )

    surviving: list[ToTState] = []
    for state, result in zip(beam, results):
        if isinstance(result, Exception):
            logger.warning("ToT L2: beam state failed entirely — dropping from beam: %s", result)
            continue
        if not state.criteria:
            logger.warning("ToT L2: beam state produced no criteria — dropping from beam")
            continue
        surviving.append(state)

    if not surviving:
        raise LLMParsingError("ToT L2: all beam states failed")

    surviving.sort(key=lambda s: s.score, reverse=True)
    kept = surviving[:beam_width]

    logger.info(
        "ToT L2: beam after pruning: %d states kept (scores: %s)",
        len(kept), [f"{s.score:.1f}" for s in kept],
    )
    emit_sse("progress", f"ToT L2: beam reduced to {len(kept)} state(s)", step="generation")
    return kept


# ---------------------------------------------------------------------------
# Level 3 — Ambitionsniveaus (bundled per HF)
# ---------------------------------------------------------------------------

async def _run_level3_for_hf(
        area: dict,
        criteria: list[dict],
        knowledge_context: str,
        k_ambition: int,
        fact_store: FactStore | None = None,
        exploit_threshold: float = TOT_EXPLOIT_THRESHOLD,
) -> list[dict]:
    """Generate + score ambition triplets for all active criteria in one HF.

    Criteria are partitioned by _mode:
      exploit → k_ambition batches in parallel, scored, best kept
      explore → 1 scored batch; criteria scoring >= exploit_threshold get a second
                batch and keep whichever scored higher
      stop    → empty triplets, no LLM calls
    """
    area_name = area["name"]
    empty = {"ambitionsniveauBasis": "", "ambitionsniveauGutePraxis": "", "ambitionsniveauVorbild": ""}
    results: list[dict] = [dict(empty) for _ in criteria]

    exploit_idxs = [i for i, k in enumerate(criteria) if k.get("_mode", CriterionMode.EXPLOIT) == CriterionMode.EXPLOIT]
    explore_idxs = [i for i, k in enumerate(criteria) if k.get("_mode") == CriterionMode.EXPLORE]
    n_stop = len(criteria) - len(exploit_idxs) - len(explore_idxs)

    async def _run_group(idxs: list[int], k: int) -> list[tuple[dict, float | None, list[dict]]]:
        """Generate k scored batches; return (best_triplet, best_score, all_candidates) per criterion."""
        crits = [criteria[i] for i in idxs]
        nc = len(crits)
        sys_, usr_ = _PromptBuilder.l3_generate_batch(area, crits)

        raws = await asyncio.gather(
            *[asyncio.create_task(_llm(usr_, system=sys_, cached_context=knowledge_context)) for _ in range(k)],
            return_exceptions=True,
        )
        batches = [_parse_batch_triplets(r, nc) for r in raws if not isinstance(r, Exception)]

        if not batches:
            return [(dict(empty), None, []) for _ in range(nc)]
        if len(batches) == 1:
            # Score even for k=1 so explore promotion can check thresholds
            es_, eu_ = _PromptBuilder.l3_evaluate_batch(area, crits, batches)
            try:
                eval_r = await _llm(eu_, system=es_, cached_context=knowledge_context)
                sm = _parse_batch_l3_scores(eval_r, nc, 1)
            except Exception as exc:
                # Evaluator crashed — keep the generated triplets, score 0.
                # The criterion still ships content; explore-promotion is just
                # skipped (correct, since we have no evidence it scored well).
                logger.warning("ToT L3: batch eval LLM failed for '%s' (k=1): %s", area_name, exc)
                sm = [[0.0] for _ in range(nc)]
            return [
                (dict(batches[0][ci]), sm[ci][0],
                 [{"score": sm[ci][0], "triplet": dict(batches[0][ci]), "selected": True}])
                for ci in range(nc)
            ]

        es_, eu_ = _PromptBuilder.l3_evaluate_batch(area, crits, batches)
        try:
            eval_r = await _llm(eu_, system=es_, cached_context=knowledge_context)
            sm = _parse_batch_l3_scores(eval_r, nc, len(batches))
        except Exception as exc:
            # Evaluator crashed — we have multiple generated batches but no
            # scores to pick the best. Fall back to batch[0] for every
            # criterion (deterministic; still better than empty triplets).
            logger.warning("ToT L3: batch eval LLM failed for '%s' (k=%d): %s", area_name, len(batches), exc)
            sm = [[0.0] * len(batches) for _ in range(nc)]
        out = []
        for ci, row in enumerate(sm):
            bi = max(range(len(row)), key=lambda i_: row[i_])
            t = dict(batches[bi][ci])
            all_cands = [
                {"score": row[j], "triplet": dict(batches[j][ci]), "selected": (j == bi)}
                for j in range(len(batches))
            ]
            out.append((t, row[bi], all_cands))
        return out

    # --- Exploit group: full k_ambition ---
    if exploit_idxs:
        logger.info("ToT L3 (bundled): HF '%s' exploit=%d k=%d", area_name, len(exploit_idxs), k_ambition)
        scored = await _run_group(exploit_idxs, k_ambition)
        for i, (triplet, score, all_cands) in zip(exploit_idxs, scored):
            triplet["_ambition_score"] = score
            results[i] = triplet
            criteria[i]["_all_triplets"] = all_cands

    # --- Explore group: 1 scored batch + optional promotion ---
    if explore_idxs:
        logger.info("ToT L3 (bundled): HF '%s' explore=%d (1 batch + optional promotion)", area_name, len(explore_idxs))
        scored1 = await _run_group(explore_idxs, 1)
        for i, (triplet, score, all_cands) in zip(explore_idxs, scored1):
            triplet["_ambition_score"] = score
            results[i] = triplet
            criteria[i]["_all_triplets"] = all_cands

        # Promote criteria that scored >= exploit_threshold
        promote = [(j, explore_idxs[j]) for j, (_, s, _) in enumerate(scored1)
                   if s is not None and s >= exploit_threshold]
        if promote:
            promo_global = [gi for _, gi in promote]
            logger.info("ToT L3 (bundled): HF '%s' promoting %d explore criteria", area_name, len(promote))
            scored2 = await _run_group(promo_global, 1)
            for (j_local, global_i), (triplet2, score2, cands2) in zip(promote, scored2):
                _, score1, cands1 = scored1[j_local]
                if score2 is not None and score1 is not None and score2 > score1:
                    triplet2["_ambition_score"] = score2
                    criteria[global_i]["_ambition_score"] = score2
                    results[global_i] = triplet2
                    merged = [dict(c, selected=False) for c in cands1] + cands2
                else:
                    merged = cands1 + [dict(c, selected=False) for c in cands2]
                criteria[global_i]["_all_triplets"] = merged

    logger.info(
        "ToT L3 (bundled): HF '%s' done — exploit=%d, explore=%d, stop=%d",
        area_name, len(exploit_idxs), len(explore_idxs), n_stop,
    )
    return results


async def _run_level3(
        state: ToTState, k_ambition: int,
        exploit_threshold: float, explore_threshold: float,
) -> list[dict]:
    emit_sse(
        "progress",
        f"ToT L3 (bundled): Generating ambition levels for {len(state.focus_areas)} Handlungsfelder in parallel…",
        step="generation",
    )

    area_by_id = {area["handlungsfeldId"]: area for area in state.focus_areas}

    # Group criteria by HF (preserving order)
    criteria_by_hf: dict[str, list[dict]] = {area["handlungsfeldId"]: [] for area in state.focus_areas}
    for k in state.criteria:
        criteria_by_hf[k["handlungsfeldId"]].append(k)

    hf_ids = list(criteria_by_hf.keys())
    results = await asyncio.gather(
        *[
            asyncio.create_task(
                _run_level3_for_hf(
                    area_by_id[hf_id],
                    criteria_by_hf[hf_id],
                    state.knowledge_context,
                    k_ambition,
                    fact_store=state.fact_store,
                    exploit_threshold=exploit_threshold,
                )
            )
            for hf_id in hf_ids
        ],
        return_exceptions=True,
    )

    empty = {"ambitionsniveauBasis": "", "ambitionsniveauGutePraxis": "", "ambitionsniveauVorbild": ""}

    # Map kriteriumId → triplet
    criterion_to_triplet: dict[str, dict] = {}
    for hf_id, result in zip(hf_ids, results):
        if isinstance(result, Exception):
            logger.warning("ToT L3: HF '%s' batch failed: %s", hf_id, result)
            for k in criteria_by_hf[hf_id]:
                criterion_to_triplet[k["kriteriumId"]] = dict(empty)
            continue
        for k, triplet in zip(criteria_by_hf[hf_id], result):
            criterion_to_triplet[k["kriteriumId"]] = triplet

    for criterion in state.criteria:
        triplet = criterion_to_triplet.get(criterion["kriteriumId"], empty)
        criterion.update({
            "ambitionsniveauBasis": triplet.get("ambitionsniveauBasis", ""),
            "ambitionsniveauGutePraxis": triplet.get("ambitionsniveauGutePraxis", ""),
            "ambitionsniveauVorbild": triplet.get("ambitionsniveauVorbild", ""),
        })
        criterion["_ambition_score"] = triplet.get("_ambition_score")

    n_exploit = sum(1 for k in state.criteria if k.get("_mode", CriterionMode.EXPLOIT) == CriterionMode.EXPLOIT)
    n_explore = sum(1 for k in state.criteria if k.get("_mode") == CriterionMode.EXPLORE)
    n_stop    = len(state.stopped_criteria)
    emit_sse("progress", f"ToT L3: exploit={n_exploit}, explore={n_explore}, stopped={n_stop} criteria", step="generation")
    emit_sse("progress", f"ToT L3 (bundled): Ambition levels complete for {len(state.criteria)} criteria",
             step="generation")
    return state.criteria


async def _run_level3_beam(
        beam: list[ToTState], k_ambition: int,
        exploit_threshold: float, explore_threshold: float,
) -> None:
    # Try L3 on the best beam state first; on failure, fall back to the next-best
    # state and so on. This preserves the "branch failure = score 0, use another"
    # property at the beam-state level — without it, beam[0] crashing left
    # criteria with all-empty ambition triplets even when beam[1] could have
    # produced them.
    emit_sse("progress", "ToT L3: Running on best beam state…", step="generation")

    for idx, state in enumerate(beam):
        try:
            await _run_level3(state, k_ambition, exploit_threshold, explore_threshold)
            if idx > 0:
                logger.warning(
                    "ToT L3: beam[0..%d] failed; succeeded on beam[%d] — swapping to front",
                    idx - 1, idx,
                )
                beam[0], beam[idx] = beam[idx], beam[0]
            elif len(beam) > 1:
                logger.info("ToT L3: ran on beam[0]; %d other beam state(s) skipped", len(beam) - 1)
            return
        except Exception as e:
            logger.warning("ToT L3: beam state %d failed: %s", idx, e)

    logger.warning("ToT L3: all %d beam states failed — criteria will ship with empty triplets", len(beam))


# ---------------------------------------------------------------------------
# Final assembly
# ---------------------------------------------------------------------------

def _assemble_json(state: ToTState) -> list[dict]:
    result = []
    for criterion in state.criteria:
        area = next(
            (a for a in state.focus_areas if a["handlungsfeldId"] == criterion["handlungsfeldId"]),
            None,
        )
        if area is None:
            logger.warning("ToT: no focus area for criterion %s — skipping", criterion.get("kriteriumId"))
            continue
        entry = {
            "handlungsfeldId": area["handlungsfeldId"],
            "handlungsfeld": area["name"],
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
# Tree visualization (unchanged except file-name suffix)
# ---------------------------------------------------------------------------

def _build_tree_visualization(
        l1_candidates_info: _L1CandidatesInfo,
        beam: list[ToTState],
        n_votes: int,
        k_amb: int,
) -> str:
    SEP = "=" * 60
    lines: list[str] = [SEP, "ToT BFS BUNDLED TREE VISUALIZATION", SEP, ""]

    lines.append(f"=== LEVEL 1: Handlungsfelder ({len(l1_candidates_info)} candidates, {n_votes} votes) ===")
    lines.append("")

    beam_area_name_sets = [
        frozenset(area["name"] for area in state.focus_areas)
        for state in beam
    ]

    for rank, (area_set, votes) in enumerate(l1_candidates_info, start=1):
        area_names = [area["name"] for area in area_set]
        preview = ", ".join(area_names)
        candidate_name_set = frozenset(area_names)
        beam_marker = " *BEAM*" if candidate_name_set in beam_area_name_sets else ""
        lines.append(f"  Candidate {rank} [votes: {votes}/{n_votes}]{beam_marker}")
        lines.append(f"    HFs: {preview}")
    lines.append("")

    lines.append("=== LEVEL 2: Ausschreibungskriterien ===")
    lines.append("")

    for state_idx, state in enumerate(beam):
        lines.append(f"  Beam State {state_idx} (L2 avg score: {state.score:.1f}/10, {len(state.criteria)} criteria)")
        area_by_id = {area["handlungsfeldId"]: area for area in state.focus_areas}
        criteria_by_area: dict[str, list[dict]] = {}
        for k in state.criteria:
            criteria_by_area.setdefault(k["handlungsfeldId"], []).append(k)
        stopped_by_area: dict[str, list[dict]] = {}
        for k in state.stopped_criteria:
            stopped_by_area.setdefault(k.get("handlungsfeldId", ""), []).append(k)

        # Iterate all focus areas so HFs with only STOP criteria still render.
        for area_id, area in area_by_id.items():
            active = criteria_by_area.get(area_id, [])
            stopped = stopped_by_area.get(area_id, [])
            if not active and not stopped:
                continue
            lines.append(f'    HF "{area["name"]}":')
            for k in active:
                score = k.get("_score", 0.0)
                mode  = k.get("_mode", CriterionMode.EXPLOIT).upper()
                text  = k.get("ausschreibungskriterium", "")
                lines.append(f'      {k["kriteriumId"]} [{score:.1f}/10] [{mode}] "{text}"')
            for k in stopped:
                score = k.get("_score", 0.0)
                text  = k.get("ausschreibungskriterium", "")
                lines.append(f'      (stopped) [{score:.1f}/10] [STOP] "{text}"')
        lines.append("")

    lines.append("=== LEVEL 3: Ambitionsniveaus ===")
    lines.append("")

    for state_idx, state in enumerate(beam):
        lines.append(f"  Beam State {state_idx}:")
        for k in state.criteria:
            amb = k.get("_ambition_score")
            score_str = "n/a (not scored)" if amb is None else f"{amb:.1f}/10"
            lines.append(f"    {k['kriteriumId']} [ambition: {score_str}]")
            basis = k.get("ambitionsniveauBasis") or ""
            gute = k.get("ambitionsniveauGutePraxis") or ""
            vorbild = k.get("ambitionsniveauVorbild") or ""
            lines.append(f"      Basis:       {basis or '[leer]'}")
            lines.append(f"      Gute Praxis: {gute or '[leer]'}")
            lines.append(f"      Vorbild:     {vorbild or '[leer]'}")
        lines.append("")

    lines.append(SEP)
    lines.append(f"Best state: Beam State 0 (final score: {beam[0].score:.1f})")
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
        raise ValueError("ToT-BFS-Bundled generator requires either chunks or verified pairs")

    knowledge_context = fact_store.full

    n_hf = resolve("tot_n_handlungsfelder", TOT_N_HANDLUNGSFELDER)
    k_hf = resolve("tot_k_hf_candidates", TOT_K_HF_CANDIDATES)
    n_votes = resolve("tot_n_votes_hf", TOT_N_VOTES_HF)
    k_krit = resolve("tot_k_kriterien", TOT_K_KRITERIEN)
    n_per_hf = resolve("tot_n_kriterien_per_hf", TOT_N_KRITERIEN_PER_HF)
    k_amb = resolve("tot_k_ambition", TOT_K_AMBITION)
    beam_width = resolve("tot_beam_width", TOT_BEAM_WIDTH)
    dependent_context = resolve("tot_dependent_context", TOT_DEPENDENT_CONTEXT)
    exploit_threshold = resolve("tot_exploit_threshold", TOT_EXPLOIT_THRESHOLD)
    explore_threshold = resolve("tot_explore_threshold", TOT_EXPLORE_THRESHOLD)

    state_proto = ToTState(
        sector=sector or prompt,
        knowledge_context=knowledge_context,
        original_prompt=prompt,
        fact_store=fact_store if dependent_context else None,
    )

    logger.info(
        "ToT-BFS-Bundled: sektor=%s, n_hf=%d, k_hf=%d, n_votes=%d, k_krit=%d, n_per_hf=%d, k_amb=%d, beam_width=%d, exploit_t=%.1f, explore_t=%.1f",
        sector, n_hf, k_hf, n_votes, k_krit, n_per_hf, k_amb, beam_width, exploit_threshold, explore_threshold,
    )
    emit_sse("progress", "Starting Tree of Thoughts BFS (bundled) generation…", step="generation")

    beam, l1_candidates_info = await _run_level1(
        state_proto, n_hf=n_hf, k_candidates=k_hf, n_votes=n_votes, beam_width=beam_width,
    )
    beam = await _run_level2_beam(beam, k_kriterien=k_krit, n_per_hf=n_per_hf, beam_width=beam_width)
    await _run_level3_beam(beam, k_ambition=k_amb, exploit_threshold=exploit_threshold, explore_threshold=explore_threshold)

    best_state = beam[0]
    logger.info(
        "ToT-BFS-Bundled: best beam state score=%.2f, %d criteria",
        best_state.score, len(best_state.criteria),
    )

    if run_dir is not None:
        tree_text = _build_tree_visualization(l1_candidates_info, beam, n_votes, k_amb)
        tree_file = run_dir / "generator_tot_bfs_bundled_tree.txt"
        tree_file.write_text(tree_text, encoding="utf-8")
        logger.info("ToT-BFS-Bundled: tree visualization written to %s", tree_file)
        html_file = run_dir / "generator_tot_bfs_bundled_tree.html"
        html_file.write_text(
            build_bfs_tree_html(l1_candidates_info, beam, n_votes, k_amb),
            encoding="utf-8",
        )
        logger.info("ToT-BFS-Bundled: HTML tree visualization written to %s", html_file)

    for k in best_state.criteria:
        k.pop("_score", None)
        k.pop("_ambition_score", None)
        k.pop("_mode", None)

    rows = _assemble_json(best_state)
    rows = _inject_sources(rows, fact_store)
    rows = _filter_unsourced(rows, log_prefix="ToT-BFS-Bundled")

    if run_dir is not None:
        prompt_file = run_dir / "generator_tot_bfs_bundled_prompt.txt"
        prompt_file.write_text(
            f"=== WISSENSKONTEXT ===\n{knowledge_context}...\n\n"
            f"=== HYPERPARAMS ===\n"
            f"n_hf={n_hf}, k_hf={k_hf}, n_votes={n_votes}, "
            f"k_krit={k_krit}, n_per_hf={n_per_hf}, k_amb={k_amb}, beam_width={beam_width}\n\n"
            f"=== BEAM SCORES ===\n"
            + "\n".join(
                f"  state {i}: score={s.score:.2f}, {len(s.criteria)} criteria"
                for i, s in enumerate(beam)
            )
            + f"\n\n=== RESULT ===\n{len(rows)} rows generated",
            encoding="utf-8",
        )

    logger.info("ToT-BFS-Bundled: generated %d criteria rows", len(rows))
    emit_sse("progress", f"ToT-BFS-Bundled complete: {len(rows)} criteria rows", step="generation")

    return json.dumps(rows, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Sync wrapper and BaseGenerator
# ---------------------------------------------------------------------------

def generate_json_tot_bfs_bundled(
        prompt: str,
        sector: str | None = None,
        chunks: list[RagChunk] | None = None,
        web_raw: WebSearchRawResponse | None = None,
        verified: list[VerificationResult] | None = None,
        run_dir: Path | None = None,
) -> str:
    return asyncio.run(
        _generate_async(prompt, sector=sector, chunks=chunks, web_raw=web_raw, verified=verified, run_dir=run_dir)
    )


class TotBfsBundledGenerator(_BaseGenerator):
    """ToT-BFS generator with bundled LLM calls: one batch per HF for L2 scoring and L3 generation."""

    def generate(self, inp: GeneratorInput) -> str:
        if inp.chunks is None and inp.verified is None:
            raise ValueError("TotBfsBundledGenerator requires either chunks or verified pairs.")
        return generate_json_tot_bfs_bundled(
            prompt=inp.prompt,
            sector=inp.sector,
            chunks=inp.chunks,
            web_raw=inp.web_raw,
            verified=inp.verified,
            run_dir=inp.run_dir,
        )

    async def async_generate(self, inp: GeneratorInput) -> str:
        if inp.chunks is None and inp.verified is None:
            raise ValueError("TotBfsBundledGenerator requires either chunks or verified pairs.")
        return await _generate_async(
            prompt=inp.prompt,
            sector=inp.sector,
            chunks=inp.chunks,
            web_raw=inp.web_raw,
            verified=inp.verified,
            run_dir=inp.run_dir,
        )
