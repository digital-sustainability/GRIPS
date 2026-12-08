"""
Tree of Thoughts (BFS) Generator — generates procurement criteria via a
three-level breadth-first Tree of Thoughts approach.

Hierarchy (maps to ToT levels):
  Level 1 — Handlungsfelder          (generate k candidate sets, vote, keep top beam_width)
  Level 2 — Ausschreibungskriterien  (per HF: propose k, score each, keep top b; all beam states run in parallel)
  Level 3 — Ambitionsniveaus         (per Kriterium: sample k triplets, score, pick best; all beam states run in parallel)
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
    _PromptBuilder,
    _assemble_json,
    _build_fact_store_from_chunks,
    _build_fact_store_from_verified,
    _extract_best_set,
    _extract_score,
    _filter_unsourced,
    _generate_and_score_triplet,
    _inject_sources,
    _llm,
    _llm_parallel,
    _parse_json,
    _score_kriterium,
    classify_mode,
)

logger = get_logger("generator-tot-bfs")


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
# Level 1 — Handlungsfelder
# ---------------------------------------------------------------------------

async def _run_level1(
        state_proto: ToTState,
        n_hf: int,
        k_candidates: int,
        n_votes: int,
        beam_width: int,
) -> tuple[list[ToTState], _L1CandidatesInfo]:
    emit_sse("progress", f"ToT L1: Generating {k_candidates} Handlungsfeld candidates in parallel…", step="generation")

    system, user = _PromptBuilder.l1_generate(state_proto.sector, n_hf)
    raw_sets = await _llm_parallel(user, k_candidates, system=system, cached_context=state_proto.knowledge_context, temperature=TOT_L1_TEMPERATURE)

    candidate_sets: list[list[dict]] = []
    for raw in raw_sets:
        try:
            candidate_sets.append(_parse_json(raw, caller="tot-bfs"))
        except (json.JSONDecodeError, LLMParsingError):
            logger.warning("ToT L1: could not parse HF set — skipping")

    if not candidate_sets:
        raise LLMParsingError("ToT L1: no valid Handlungsfeld sets were generated")

    # ── Vote to rank candidates ───────────────────────────────────────────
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
        # Only one candidate — give it all votes so it becomes the beam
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
# Level 2 — Ausschreibungskriterien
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
) -> tuple[list[dict], float]:
    area_name = area["name"]
    logger.info("ToT L2: generating %d criteria for HF '%s'", k_kriterien, area_name)

    system, user = _PromptBuilder.l2_generate(sector, area, all_areas, k_kriterien)
    raw = await _llm(user, system=system, cached_context=knowledge_context)

    try:
        candidates = _parse_json(raw, caller="tot-bfs")
    except (json.JSONDecodeError, LLMParsingError):
        logger.warning("ToT L2: could not parse criteria for '%s' — skipping", area_name)
        return [], 0.0

    emit_sse("progress", f"ToT L2: Scoring {len(candidates)} criteria for '{area_name}' in parallel…", step="generation")

    score_results = await asyncio.gather(
        *[asyncio.create_task(_score_kriterium(area, knowledge_context, k)) for k in candidates],
        return_exceptions=True,
    )

    scored: list[tuple[float, dict]] = []
    for result in score_results:
        if isinstance(result, Exception):
            logger.warning("ToT L2: scoring call failed — skipping")
            continue
        scored.append(result)

    scored_sorted = sorted(scored, key=lambda x: x[0], reverse=True)

    # Threshold-based selection: keep all above explore_threshold, capped at n_per_hf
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
        "ToT L2: kept %d/%d criteria for '%s' (avg score %.1f, %d stopped)",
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
# Level 3 — Ambitionsniveaus  (individual helpers unchanged)
# ---------------------------------------------------------------------------

async def _run_level3_for_kriterium(
        area: dict, criterion: dict, knowledge_context: str, k_ambition: int,
        fact_store: FactStore | None = None,
        mode: CriterionMode = CriterionMode.EXPLOIT,
        exploit_threshold: float = TOT_EXPLOIT_THRESHOLD,
) -> tuple[dict, float | None]:
    _empty = {"ambitionsniveauBasis": "", "ambitionsniveauGutePraxis": "", "ambitionsniveauVorbild": ""}

    if mode == CriterionMode.STOP:
        criterion["_all_triplets"] = []
        return _empty, None

    if mode == CriterionMode.EXPLORE:
        score1, triplet1 = await _generate_and_score_triplet(area, criterion, knowledge_context)
        candidates: list[dict] = [{"score": score1, "triplet": triplet1, "selected": True}]
        if score1 >= exploit_threshold:
            try:
                score2, triplet2 = await _generate_and_score_triplet(area, criterion, knowledge_context)
            except Exception as exc:
                logger.warning("ToT L3 EXPLORE: second triplet failed, keeping first: %s", exc)
                criterion["_all_triplets"] = candidates
                return triplet1, score1
            if score2 > score1:
                candidates[0]["selected"] = False
                candidates.append({"score": score2, "triplet": triplet2, "selected": True})
                criterion["_all_triplets"] = candidates
                return triplet2, score2
            candidates.append({"score": score2, "triplet": triplet2, "selected": False})
        criterion["_all_triplets"] = candidates
        return triplet1, score1

    # EXPLOIT
    if k_ambition == 1:
        system, user = _PromptBuilder.l3_generate(area, criterion)
        raw = await _llm(user, system=system, cached_context=knowledge_context)
        try:
            triplet = _parse_json(raw, caller="tot-bfs")
            criterion["_all_triplets"] = [{"score": None, "triplet": triplet, "selected": True}]
            return triplet, None
        except (json.JSONDecodeError, LLMParsingError):
            criterion["_all_triplets"] = []
            return _empty, None

    scored_results = await asyncio.gather(
        *[asyncio.create_task(_generate_and_score_triplet(area, criterion, knowledge_context)) for _ in range(k_ambition)],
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

    criterion["_all_triplets"] = candidates
    return _empty, 0.0


async def _run_level3(
        state: ToTState, k_ambition: int,
        exploit_threshold: float, explore_threshold: float,
) -> list[dict]:
    emit_sse(
        "progress",
        f"ToT L3: Generating ambition levels for {len(state.criteria)} criteria in parallel…",
        step="generation",
    )

    area_by_id = {area["handlungsfeldId"]: area for area in state.focus_areas}

    results = await asyncio.gather(
        *[
            asyncio.create_task(
                _run_level3_for_kriterium(
                    area_by_id[k["handlungsfeldId"]], k, state.knowledge_context, k_ambition,
                    fact_store=state.fact_store,
                    mode=k.get("_mode", CriterionMode.EXPLOIT),
                    exploit_threshold=exploit_threshold,
                )
            )
            for k in state.criteria
        ],
        return_exceptions=True,
    )

    for criterion, result in zip(state.criteria, results):
        if isinstance(result, Exception):
            logger.warning("ToT L3: triplet failed for criterion %s", criterion.get("kriteriumId"))
            criterion.update(
                {"ambitionsniveauBasis": "", "ambitionsniveauGutePraxis": "", "ambitionsniveauVorbild": ""})
            criterion["_ambition_score"] = None
        else:
            triplet, amb_score = result
            criterion.update(triplet)
            criterion["_ambition_score"] = amb_score

    n_exploit = sum(1 for k in state.criteria if k.get("_mode", CriterionMode.EXPLOIT) == CriterionMode.EXPLOIT)
    n_explore = sum(1 for k in state.criteria if k.get("_mode") == CriterionMode.EXPLORE)
    n_stop    = len(state.stopped_criteria)
    emit_sse("progress", f"ToT L3: exploit={n_exploit}, explore={n_explore}, stopped={n_stop} criteria", step="generation")
    emit_sse("progress", f"ToT L3: Ambition levels complete for {len(state.criteria)} criteria", step="generation")
    return state.criteria


async def _run_level3_beam(
        beam: list[ToTState], k_ambition: int,
        exploit_threshold: float, explore_threshold: float,
) -> None:
    if len(beam) > 1:
        logger.info("ToT L3: running L3 only on beam[0] — %d other beam state(s) skipped", len(beam) - 1)

    emit_sse("progress", "ToT L3: Running on best beam state…", step="generation")

    try:
        await _run_level3(beam[0], k_ambition, exploit_threshold, explore_threshold)
    except Exception as e:
        logger.warning("ToT L3: beam state 0 failed: %s", e)


# ---------------------------------------------------------------------------
# Tree visualization
# ---------------------------------------------------------------------------

def _build_tree_visualization(
        l1_candidates_info: _L1CandidatesInfo,
        beam: list[ToTState],
        n_votes: int,
        k_amb: int,
) -> str:
    SEP = "=" * 60
    lines: list[str] = [SEP, "ToT BFS TREE VISUALIZATION", SEP, ""]

    # ── Level 1 ──────────────────────────────────────────────────────────────
    lines.append(f"=== LEVEL 1: Handlungsfelder ({len(l1_candidates_info)} candidates, {n_votes} votes) ===")
    lines.append("")

    # Identify which candidate sets became beam states (by comparing HF names)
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

    # ── Level 2 ──────────────────────────────────────────────────────────────
    lines.append("=== LEVEL 2: Ausschreibungskriterien ===")
    lines.append("")

    for state_idx, state in enumerate(beam):
        lines.append(f"  Beam State {state_idx} (L2 avg score: {state.score:.1f}/10, {len(state.criteria)} criteria)")
        area_by_id = {area["handlungsfeldId"]: area for area in state.focus_areas}
        # Group active criteria by area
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

    # ── Level 3 ──────────────────────────────────────────────────────────────
    lines.append("=== LEVEL 3: Ambitionsniveaus ===")
    lines.append("")

    for state_idx, state in enumerate(beam):
        lines.append(f"  Beam State {state_idx}:")
        for k in state.criteria:
            amb = k.get("_ambition_score")
            score_str = "n/a (not scored)" if amb is None else f"{amb:.1f}/10"
            lines.append(f"    {k['kriteriumId']} [ambition: {score_str}]")
            basis = k.get("ambitionsniveauBasis") or ""
            gute  = k.get("ambitionsniveauGutePraxis") or ""
            vorbild = k.get("ambitionsniveauVorbild") or ""
            lines.append(f"      Basis:       {basis or '[leer]'}")
            lines.append(f"      Gute Praxis: {gute or '[leer]'}")
            lines.append(f"      Vorbild:     {vorbild or '[leer]'}")
        lines.append("")

    # ── Footer ────────────────────────────────────────────────────────────────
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
        raise ValueError("ToT-BFS generator requires either chunks or verified pairs")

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

    # root proto-state — not mutated, just carries sector+knowledge_context
    # fact_store is only attached when dependent_context is enabled; None disables filtering
    state_proto = ToTState(
        sector=sector or prompt,
        knowledge_context=knowledge_context,
        original_prompt=prompt,
        fact_store=fact_store if dependent_context else None,
    )

    logger.info(
        "ToT-BFS: sektor=%s, n_hf=%d, k_hf=%d, n_votes=%d, k_krit=%d, n_per_hf=%d, k_amb=%d, beam_width=%d, exploit_t=%.1f, explore_t=%.1f",
        sector, n_hf, k_hf, n_votes, k_krit, n_per_hf, k_amb, beam_width, exploit_threshold, explore_threshold,
    )
    emit_sse("progress", "Starting Tree of Thoughts (BFS) generation…", step="generation")

    beam, l1_candidates_info = await _run_level1(state_proto, n_hf=n_hf, k_candidates=k_hf, n_votes=n_votes, beam_width=beam_width)

    beam = await _run_level2_beam(beam, k_kriterien=k_krit, n_per_hf=n_per_hf, beam_width=beam_width)

    await _run_level3_beam(beam, k_ambition=k_amb, exploit_threshold=exploit_threshold, explore_threshold=explore_threshold)

    # pick the highest-scoring state (beam is already sorted by score)
    best_state = beam[0]
    logger.info(
        "ToT-BFS: best beam state score=%.2f, %d criteria",
        best_state.score, len(best_state.criteria),
    )

    if run_dir is not None:
        tree_text = _build_tree_visualization(l1_candidates_info, beam, n_votes, k_amb)
        tree_file = run_dir / "generator_tot_bfs_tree.txt"
        tree_file.write_text(tree_text, encoding="utf-8")
        logger.info("ToT-BFS: tree visualization written to %s", tree_file)
        html_file = run_dir / "generator_tot_bfs_tree.html"
        html_file.write_text(
            build_bfs_tree_html(l1_candidates_info, beam, n_votes, k_amb),
            encoding="utf-8",
        )
        logger.info("ToT-BFS: HTML tree visualization written to %s", html_file)

    for k in best_state.criteria:
        k.pop("_score", None)
        k.pop("_ambition_score", None)
        k.pop("_mode", None)

    rows = _assemble_json(best_state.focus_areas, best_state.criteria)

    rows = _inject_sources(rows, fact_store)
    rows = _filter_unsourced(rows, log_prefix="ToT-BFS")

    if run_dir is not None:
        prompt_file = run_dir / "generator_tot_bfs_prompt.txt"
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

    logger.info("ToT-BFS: generated %d criteria rows", len(rows))
    emit_sse("progress", f"ToT-BFS complete: {len(rows)} criteria rows", step="generation")

    return json.dumps(rows, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Sync wrapper and BaseGenerator
# ---------------------------------------------------------------------------

def generate_json_tot_bfs(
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


class TotBeamDependentContextBfsGenerator(_BaseGenerator):
    """Tree-of-Thought BFS generator: explores criteria breadth-first across ambition levels."""

    def generate(self, inp: GeneratorInput) -> str:
        """Generate criteria JSON via synchronous ToT-BFS search.

        Args:
            inp: GeneratorInput with either ``chunks`` or ``verified`` populated.

        Returns:
            JSON string of generated criteria rows.
        """
        if inp.chunks is None and inp.verified is None:
            raise ValueError("TotBfsGenerator requires either chunks or verified pairs.")
        return generate_json_tot_bfs(
            prompt=inp.prompt,
            sector=inp.sector,
            chunks=inp.chunks,
            web_raw=inp.web_raw,
            verified=inp.verified,
            run_dir=inp.run_dir,
        )

    async def async_generate(self, inp: GeneratorInput) -> str:
        """Generate criteria JSON via async ToT-BFS search (SSE-friendly).

        Runs the native async path so SSE progress events stay on the same
        event loop where ``set_sse_queue()`` was called.

        Args:
            inp: GeneratorInput with either ``chunks`` or ``verified`` populated.

        Returns:
            JSON string of generated criteria rows.
        """
        if inp.chunks is None and inp.verified is None:
            raise ValueError("TotBfsGenerator requires either chunks or verified pairs.")
        return await _generate_async(
            prompt=inp.prompt,
            sector=inp.sector,
            chunks=inp.chunks,
            web_raw=inp.web_raw,
            verified=inp.verified,
            run_dir=inp.run_dir,
        )