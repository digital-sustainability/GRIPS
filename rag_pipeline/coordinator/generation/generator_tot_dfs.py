"""
Tree of Thoughts (DFS) Generator — generates procurement criteria via a
three-level depth-first Tree of Thoughts approach with DPTS-style adaptive
thresholds (Ding et al., ACL 2025).

Hierarchy:
  Level 1 — Handlungsfelder          (single LLM call, pure DFS — no beam/voting)
  Level 2 — Ausschreibungskriterien  (sequential per HF: k candidates, parallel scoring,
                                      adaptive θes/θds classification, HF backtrack on low yield)
  Level 3 — Ambitionsniveaus         (parallel within HF: EXPLOIT=k attempts, EXPLORE+Deep Seek,
                                      STOP=Early Stop skip)

Key difference from BFS:
  HFs are processed sequentially, not in parallel. This enables DPTS adaptive thresholds
  (Eq. 2) that tighten between HFs: θes starts mean-based and switches to max-based after
  t_star observations. Two separate AdaptiveThresholds instances track L2 and L3 scores.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path

from config import (
    TOT_L1_TEMPERATURE,
    TOT_EXPLOIT_THRESHOLD,
    TOT_EXPLORE_THRESHOLD,
    DFS_N_HANDLUNGSFELDER,
    DFS_K_KRITERIEN,
    DFS_N_PER_HF,
    DFS_MIN_CRITERIA_PER_HF,
    DFS_MAX_HF_RETRIES,
    DFS_K_AMBITION,
    DFS_LAMBDA_ES,
    DFS_LAMBDA_DS,
    DFS_T_STAR,
    DFS_EXPLORE_BAND_WIDTH,
    DFS_ES_PERCENTILE,
)
from shared.run_config import resolve
from shared.schemas import RagChunk, VerificationResult, WebSearchRawResponse
from shared.logging_config import get_logger
from shared.exceptions import LLMParsingError
from shared.sse_context import emit_sse
from shared.tot_html_viz import build_dfs_tree_html
from coordinator.generation.generator_base import BaseGenerator as _BaseGenerator, GeneratorInput
from coordinator.generation.generator_tot_common import (
    AdaptiveThresholds,
    CriterionMode,
    FactStore,
    _PromptBuilder,
    _assemble_json,
    _build_fact_store_from_chunks,
    _build_fact_store_from_verified,
    _filter_unsourced,
    _generate_and_score_triplet,
    _inject_sources,
    _llm,
    _parse_json,
    _score_kriterium,
)

logger = get_logger("generator-tot-dfs")


# ---------------------------------------------------------------------------
# DFS accumulated state
# ---------------------------------------------------------------------------

@dataclass
class DfsState:
    sector: str
    knowledge_context: str
    original_prompt: str = ""
    focus_areas: list[dict] = field(default_factory=list)
    criteria: list[dict] = field(default_factory=list)
    stopped_criteria: list[dict] = field(default_factory=list)
    fact_store: FactStore | None = field(default=None, repr=False)


# ---------------------------------------------------------------------------
# Level 1 — Handlungsfelder (pure DFS: single call, no voting/beam)
# ---------------------------------------------------------------------------

async def _run_level1_dfs(state: DfsState, n_hf: int) -> None:
    emit_sse("progress", f"ToT DFS L1: Generating {n_hf} Handlungsfelder…", step="generation")
    system, user = _PromptBuilder.l1_generate(state.sector, n_hf)
    try:
        raw = await _llm(user, system=system, cached_context=state.knowledge_context, temperature=TOT_L1_TEMPERATURE)
    except Exception as exc:
        raise LLMParsingError(f"ToT DFS L1: LLM call failed (single point of failure for DFS): {exc}") from exc
    try:
        areas = _parse_json(raw, caller="tot-dfs")
    except (json.JSONDecodeError, LLMParsingError) as exc:
        raise LLMParsingError(f"ToT DFS L1: could not parse Handlungsfelder: {exc}") from exc
    for i, area in enumerate(areas, start=1):
        area["handlungsfeldId"] = f"HF-{i:03d}"
    state.focus_areas = areas
    emit_sse("progress", f"ToT DFS L1: {len(areas)} Handlungsfelder generated", step="generation")


# ---------------------------------------------------------------------------
# Level 2 — Ausschreibungskriterien (DFS: sequential per HF, adaptive thresholds)
# ---------------------------------------------------------------------------

async def _run_level2_dfs_for_hf(
        sector: str,
        knowledge_context: str,
        area: dict,
        all_areas: list[dict],
        k_kriterien: int,
        n_per_hf: int,
        l2_thresholds: AdaptiveThresholds,
        max_hf_retries: int,
        min_criteria_per_hf: int,
        criterion_counter_start: int,
) -> tuple[list[dict], list[dict], int]:
    """Generate, score, and classify criteria for one HF with adaptive thresholds.

    Observes each L2 score into l2_thresholds, which updates θes/θds for subsequent
    HFs. Retries up to max_hf_retries when too few criteria pass the Early Stop gate.
    Returns (kept, stopped, retries) with kriteriumId assigned to kept entries.
    """
    area_name = area["name"]
    kept: list[dict] = []
    stopped: list[dict] = []

    for attempt in range(max_hf_retries + 1):
        system, user = _PromptBuilder.l2_generate(sector, area, all_areas, k_kriterien)
        try:
            raw = await _llm(user, system=system, cached_context=knowledge_context)
        except Exception as exc:
            # Treat LLM transport/API errors the same as parse errors: this attempt
            # produced no candidates → score-of-0 for the branch, retry continues.
            logger.warning("ToT DFS L2: LLM call failed for '%s' attempt %d: %s", area_name, attempt, exc)
            continue

        try:
            candidates = _parse_json(raw, caller="tot-dfs")
        except (json.JSONDecodeError, LLMParsingError):
            logger.warning("ToT DFS L2: parse error for '%s' attempt %d", area_name, attempt)
            continue

        score_results = await asyncio.gather(
            *[asyncio.create_task(_score_kriterium(area, knowledge_context, c)) for c in candidates],
            return_exceptions=True,
        )

        attempt_kept: list[dict] = []
        attempt_stopped: list[dict] = []

        for result in score_results:
            if isinstance(result, Exception):
                logger.warning("ToT DFS L2: scoring failed for criterion in '%s'", area_name)
                continue
            score, criterion = result
            mode = l2_thresholds.classify(score)
            l2_thresholds.observe(score)
            criterion["_score"] = score
            criterion["_mode"] = mode
            if mode == CriterionMode.STOP:
                attempt_stopped.append(criterion)
            else:
                attempt_kept.append(criterion)

        # Keep processing order (LLM output order) so K-IDs in the visualization
        # match the actual classify/observe sequence. Truncate to n_per_hf if needed.
        attempt_kept = attempt_kept[:n_per_hf]

        if len(attempt_kept) >= min_criteria_per_hf:
            kept, stopped = attempt_kept, attempt_stopped
            break

        if attempt < max_hf_retries:
            logger.info(
                "ToT DFS L2: HF '%s' — only %d/%d criteria passed "
                "(θes=%.2f, θds=%.2f); retrying %d/%d",
                area_name, len(attempt_kept), len(candidates),
                l2_thresholds.theta_es(), l2_thresholds.theta_ds(),
                attempt + 1, max_hf_retries,
            )
            emit_sse(
                "progress",
                f"ToT DFS L2: HF '{area_name}' — only {len(attempt_kept)} criteria passed, retrying…",
                step="generation",
            )
        else:
            kept, stopped = attempt_kept, attempt_stopped

    for i, k in enumerate(kept, start=criterion_counter_start):
        k["kriteriumId"] = f"K-{i:03d}"
        k["handlungsfeldId"] = area["handlungsfeldId"]
        k["handlungsfeld"] = area_name

    for k in stopped:
        k["handlungsfeldId"] = area["handlungsfeldId"]
        k["handlungsfeld"] = area_name

    logger.info(
        "ToT DFS L2: HF '%s' — kept=%d stopped=%d retries=%d (θes=%.2f, θds=%.2f)",
        area_name, len(kept), len(stopped), attempt,
        l2_thresholds.theta_es(), l2_thresholds.theta_ds(),
    )
    return kept, stopped, attempt


# ---------------------------------------------------------------------------
# Level 3 — Ambitionsniveaus (DFS: per-criterion with Deep Seek / Early Stop)
# ---------------------------------------------------------------------------

async def _run_level3_dfs_for_criterion(
        area: dict,
        criterion: dict,
        knowledge_context: str,
        k_ambition: int,
        l3_thresholds: AdaptiveThresholds,
) -> None:
    """Generate ambition levels for one criterion, mutating it in-place.

    EXPLOIT (score ≥ θds at L2): k_ambition parallel attempts, pick highest score.
    EXPLORE (θes ≤ score < θds at L2):
      - Generate 1 triplet, score it, observe into l3_thresholds.
      - Deep Seek: if L3 score ≥ θds → generate 1 more, keep the better one.
      - Early Stop: if L3 score < θes → accept as-is, skip retry.
    STOP (score < θes at L2): empty triplet, skip L3 entirely.

    Observes each L3 score into l3_thresholds, tightening thresholds for later criteria.
    """
    _empty = {"ambitionsniveauBasis": "", "ambitionsniveauGutePraxis": "", "ambitionsniveauVorbild": ""}
    mode = criterion.get("_mode", CriterionMode.EXPLOIT)

    if mode == CriterionMode.STOP:
        criterion.update(_empty)
        criterion["_ambition_score"] = None
        criterion["_all_triplets"] = []
        return

    if mode == CriterionMode.EXPLOIT:
        results = await asyncio.gather(
            *[asyncio.create_task(_generate_and_score_triplet(area, criterion, knowledge_context))
              for _ in range(k_ambition)],
            return_exceptions=True,
        )
        candidates = [
            {"score": s, "triplet": t, "selected": False}
            for r in results if not isinstance(r, Exception)
            for s, t in [r]
        ]
        valid = [c for c in candidates if c["score"] > 0]
        if valid:
            valid.sort(key=lambda c: c["score"], reverse=True)
            valid[0]["selected"] = True
            best = valid[0]
            l3_thresholds.observe(best["score"])
            criterion.update(best["triplet"])
            criterion["_ambition_score"] = best["score"]
        else:
            criterion.update(_empty)
            criterion["_ambition_score"] = 0.0
        criterion["_all_triplets"] = candidates
        return

    # EXPLORE: one attempt, then Deep Seek or Early Stop
    score1, triplet1 = await _generate_and_score_triplet(area, criterion, knowledge_context)
    candidates = [{"score": score1, "triplet": triplet1, "selected": True}]

    if score1 >= l3_thresholds.theta_ds() and score1 < l3_thresholds.score_ceiling:
        # Deep Seek: strong signal — generate one more and keep the better one.
        # Skip if already at ceiling; no second attempt can improve on a perfect score.
        # Observe score1 now so the second attempt benefits from the updated thresholds.
        l3_thresholds.observe(score1)
        criterion["_l3_deep_seeked"] = True
        try:
            score2, triplet2 = await _generate_and_score_triplet(area, criterion, knowledge_context)
            l3_thresholds.observe(score2)
            candidates.append({"score": score2, "triplet": triplet2, "selected": False})
            if score2 > score1:
                candidates[0]["selected"] = False
                candidates[1]["selected"] = True
                criterion.update(triplet2)
                criterion["_ambition_score"] = score2
            else:
                criterion.update(triplet1)
                criterion["_ambition_score"] = score1
        except Exception as exc:
            logger.warning("ToT DFS L3 Deep Seek: second triplet failed for %s: %s",
                           criterion.get("kriteriumId"), exc)
            criterion.update(triplet1)
            criterion["_ambition_score"] = score1
    elif score1 < l3_thresholds.theta_es():
        # Early Stop: low confidence — accept as-is, don't retry
        l3_thresholds.observe(score1)
        logger.debug(
            "ToT DFS L3 Early Stop: %s score=%.1f < θes=%.2f",
            criterion.get("kriteriumId"), score1, l3_thresholds.theta_es(),
        )
        criterion["_l3_early_stopped"] = True
        criterion.update(triplet1)
        criterion["_ambition_score"] = score1
    else:
        # Between θes and θds: accept single attempt as-is
        l3_thresholds.observe(score1)
        criterion.update(triplet1)
        criterion["_ambition_score"] = score1

    criterion["_all_triplets"] = candidates


# ---------------------------------------------------------------------------
# Tree visualization
# ---------------------------------------------------------------------------

def _build_dfs_tree_visualization(
        state: DfsState,
        hf_snapshots: list[dict],
        l2_thresholds: AdaptiveThresholds,
        l3_thresholds: AdaptiveThresholds,
) -> str:
    SEP = "=" * 60
    lines: list[str] = [SEP, "ToT DFS TREE VISUALIZATION", SEP, ""]
    snap_by_id = {s["hf_id"]: s for s in hf_snapshots}

    lines.append("=== LEVEL 1: Handlungsfelder (pure DFS — single call, no voting) ===\n")
    for area in state.focus_areas:
        lines.append(f"  {area['handlungsfeldId']}: {area['name']} — {area.get('beschreibung', '')}")
    lines.append("")

    lines.append(
        f"=== LEVEL 2+3: Sequential DFS Traversal "
        f"(L2 final: θes={l2_thresholds.theta_es():.2f} θds={l2_thresholds.theta_ds():.2f} | "
        f"L3 final: θes={l3_thresholds.theta_es():.2f} θds={l3_thresholds.theta_ds():.2f}) ===\n"
    )
    criteria_by_area: dict[str, list[dict]] = {}
    for k in state.criteria:
        criteria_by_area.setdefault(k["handlungsfeldId"], []).append(k)
    stopped_by_area: dict[str, list[dict]] = {}
    for k in state.stopped_criteria:
        stopped_by_area.setdefault(k.get("handlungsfeldId", ""), []).append(k)

    for area in state.focus_areas:
        aid = area["handlungsfeldId"]
        active = criteria_by_area.get(aid, [])
        stopped = stopped_by_area.get(aid, [])
        snap = snap_by_id.get(aid, {})
        retry_tag = f" [retried {snap['retries']}x]" if snap.get("retries") else ""
        lines.append(
            f'  {aid} "{area["name"]}"'
            f' [L2 at entry: θes={snap.get("l2_theta_es", "?"):.2f} θds={snap.get("l2_theta_ds", "?"):.2f}]'
            f'{retry_tag}'
        )
        for k in active:
            score = k.get("_score", 0.0)
            mode = k.get("_mode", CriterionMode.EXPLOIT)
            mode_str = mode.value.upper() if hasattr(mode, "value") else str(mode).upper()
            amb = k.get("_ambition_score")
            amb_str = "n/a" if amb is None else f"{amb:.1f}"
            ds_tag = " [DEEP SEEK]" if k.get("_l3_deep_seeked") else ""
            es_tag = " [L3 EARLY STOP]" if k.get("_l3_early_stopped") else ""
            text = k.get("ausschreibungskriterium", "")[:80]
            lines.append(f'    {k["kriteriumId"]} L2={score:.1f}/10 [{mode_str}] L3={amb_str}/10{ds_tag}{es_tag} "{text}…"')
        for k in stopped:
            score = k.get("_score", 0.0)
            text = k.get("ausschreibungskriterium", "")[:80]
            lines.append(f'    (L2-stopped) {score:.1f}/10 [STOP] "{text}…"')
        if not active and not stopped:
            lines.append("    (no criteria generated)")
        lines.append("")

    lines.append(SEP)
    n_exploit = sum(1 for k in state.criteria if k.get("_mode") == CriterionMode.EXPLOIT)
    n_explore = sum(1 for k in state.criteria if k.get("_mode") == CriterionMode.EXPLORE)
    n_l3_early = sum(1 for k in state.criteria if k.get("_l3_early_stopped"))
    n_deep_seek = sum(1 for k in state.criteria if k.get("_l3_deep_seeked"))
    lines.append(
        f"Total: {len(state.focus_areas)} HFs | {len(state.criteria)} criteria "
        f"(exploit={n_exploit}, explore={n_explore}) | "
        f"{len(state.stopped_criteria)} L2-stopped | {n_l3_early} L3-early-stopped | {n_deep_seek} deep-seeked"
    )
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
        raise ValueError("ToT-DFS generator requires either chunks or verified pairs")

    knowledge_context = fact_store.full

    n_hf         = resolve("dfs_n_handlungsfelder", DFS_N_HANDLUNGSFELDER)
    k_krit       = resolve("dfs_k_kriterien", DFS_K_KRITERIEN)
    n_per_hf     = resolve("dfs_n_per_hf", DFS_N_PER_HF)
    min_criteria = resolve("dfs_min_criteria_per_hf", DFS_MIN_CRITERIA_PER_HF)
    max_retries  = resolve("dfs_max_hf_retries", DFS_MAX_HF_RETRIES)
    k_amb        = resolve("dfs_k_ambition", DFS_K_AMBITION)
    lambda_es    = resolve("dfs_lambda_es", DFS_LAMBDA_ES)
    lambda_ds    = resolve("dfs_lambda_ds", DFS_LAMBDA_DS)
    t_star       = resolve("dfs_t_star", DFS_T_STAR)
    band_width   = resolve("dfs_explore_band_width", DFS_EXPLORE_BAND_WIDTH)
    es_pct       = resolve("dfs_es_percentile", DFS_ES_PERCENTILE)

    state = DfsState(
        sector=sector or prompt,
        knowledge_context=knowledge_context,
        original_prompt=prompt,
        fact_store=fact_store,
    )

    l2_thresholds = AdaptiveThresholds(
        lambda_es=lambda_es, lambda_ds=lambda_ds, t_star=t_star,
        static_es_fallback=TOT_EXPLORE_THRESHOLD, static_ds_fallback=TOT_EXPLOIT_THRESHOLD,
        explore_band_width=band_width, es_percentile=es_pct,
    )
    l3_thresholds = AdaptiveThresholds(
        lambda_es=lambda_es, lambda_ds=lambda_ds, t_star=t_star,
        static_es_fallback=TOT_EXPLORE_THRESHOLD, static_ds_fallback=TOT_EXPLOIT_THRESHOLD,
        explore_band_width=band_width, es_percentile=es_pct,
    )

    logger.info(
        "ToT-DFS: sektor=%s n_hf=%d k_krit=%d n_per_hf=%d min_criteria=%d "
        "max_retries=%d k_amb=%d λes=%.2f λds=%.2f t*=%d band_width=%.2f es_pct=%.2f",
        sector, n_hf, k_krit, n_per_hf, min_criteria,
        max_retries, k_amb, lambda_es, lambda_ds, t_star, band_width, es_pct,
    )
    emit_sse("progress", "Starting Tree of Thoughts (DFS) generation…", step="generation")

    await _run_level1_dfs(state, n_hf)

    criterion_counter = 1
    hf_snapshots: list[dict] = []

    for hf_idx, area in enumerate(state.focus_areas):
        # Snapshot thresholds BEFORE this HF is processed — captures drift across HFs
        snapshot: dict = {
            "hf_id": area["handlungsfeldId"],
            "name": area["name"],
            "l2_theta_es": l2_thresholds.theta_es(),
            "l2_theta_ds": l2_thresholds.theta_ds(),
            "l3_theta_es": l3_thresholds.theta_es(),
            "l3_theta_ds": l3_thresholds.theta_ds(),
            "retries": 0,
        }
        hf_snapshots.append(snapshot)

        emit_sse(
            "progress",
            f"ToT DFS [{hf_idx + 1}/{len(state.focus_areas)}] '{area['name']}' — "
            f"L2 (θes={l2_thresholds.theta_es():.2f}, θds={l2_thresholds.theta_ds():.2f})…",
            step="generation",
        )

        try:
            kept, stopped, retries = await _run_level2_dfs_for_hf(
                state.sector, knowledge_context, area, state.focus_areas,
                k_krit, n_per_hf, l2_thresholds, max_retries, min_criteria,
                criterion_counter_start=criterion_counter,
            )
        except Exception as exc:
            # Treat an HF that blows up entirely as a 0-score branch: record the
            # failure on its snapshot, contribute nothing to adaptive thresholds
            # (no observe() — preserves DPTS Eq. 2 semantics), continue with the
            # next HF. Sibling HFs are unaffected.
            logger.warning("ToT DFS: HF '%s' failed entirely: %s", area["name"], exc)
            snapshot["failed"] = True
            continue

        snapshot["retries"] = retries
        state.criteria.extend(kept)
        state.stopped_criteria.extend(stopped)
        criterion_counter += len(kept)

        if not kept:
            logger.warning("ToT DFS: HF '%s' produced no criteria — skipping L3", area["name"])
            continue

        emit_sse(
            "progress",
            f"ToT DFS [{hf_idx + 1}/{len(state.focus_areas)}] '{area['name']}' — "
            f"L3 for {len(kept)} criteria "
            f"(θes={l3_thresholds.theta_es():.2f}, θds={l3_thresholds.theta_ds():.2f})…",
            step="generation",
        )

        l3_results = await asyncio.gather(
            *[asyncio.create_task(
                _run_level3_dfs_for_criterion(area, k, knowledge_context, k_amb, l3_thresholds)
            ) for k in kept],
            return_exceptions=True,
        )

        for k, result in zip(kept, l3_results):
            if isinstance(result, Exception):
                logger.warning("ToT DFS L3: failed for %s: %s", k.get("kriteriumId"), result)
                k.update({"ambitionsniveauBasis": "", "ambitionsniveauGutePraxis": "", "ambitionsniveauVorbild": ""})
                k["_ambition_score"] = None

        n_exploit = sum(1 for k in kept if k.get("_mode") == CriterionMode.EXPLOIT)
        n_explore = sum(1 for k in kept if k.get("_mode") == CriterionMode.EXPLORE)
        n_l3_early = sum(1 for k in kept if k.get("_l3_early_stopped"))
        logger.info(
            "ToT DFS: HF '%s' done — exploit=%d explore=%d l3_early_stopped=%d",
            area["name"], n_exploit, n_explore, n_l3_early,
        )

    if run_dir is not None:
        tree_text = _build_dfs_tree_visualization(state, hf_snapshots, l2_thresholds, l3_thresholds)
        (run_dir / "generator_tot_dfs_tree.txt").write_text(tree_text, encoding="utf-8")
        logger.info("ToT-DFS: text tree written to %s", run_dir / "generator_tot_dfs_tree.txt")

        html_content = build_dfs_tree_html(state, hf_snapshots, k_amb, l2_thresholds, l3_thresholds)
        (run_dir / "generator_tot_dfs_tree.html").write_text(html_content, encoding="utf-8")
        logger.info("ToT-DFS: HTML tree written to %s", run_dir / "generator_tot_dfs_tree.html")

        (run_dir / "generator_tot_dfs_prompt.txt").write_text(
            f"=== HYPERPARAMS ===\n"
            f"n_hf={n_hf}, k_krit={k_krit}, n_per_hf={n_per_hf}, min_criteria={min_criteria}, "
            f"max_retries={max_retries}, k_amb={k_amb}, λes={lambda_es}, λds={lambda_ds}, t*={t_star}, "
            f"band_width={band_width}, es_pct={es_pct}\n\n"
            f"=== ADAPTIVE THRESHOLDS (final) ===\n"
            f"L2: θes={l2_thresholds.theta_es():.2f} θds={l2_thresholds.theta_ds():.2f} (t={l2_thresholds.t})\n"
            f"L3: θes={l3_thresholds.theta_es():.2f} θds={l3_thresholds.theta_ds():.2f} (t={l3_thresholds.t})\n\n"
            f"=== RESULT ===\n{len(state.criteria)} criteria before filtering",
            encoding="utf-8",
        )

    for k in state.criteria:
        k.pop("_score", None)
        k.pop("_ambition_score", None)
        k.pop("_mode", None)
        k.pop("_l3_early_stopped", None)
        k.pop("_l3_deep_seeked", None)
        k.pop("_all_triplets", None)

    rows = _assemble_json(state.focus_areas, state.criteria)
    rows = _inject_sources(rows, fact_store)
    rows = _filter_unsourced(rows, log_prefix="ToT-DFS")

    logger.info("ToT-DFS: generated %d criteria rows", len(rows))
    emit_sse("progress", f"ToT-DFS complete: {len(rows)} criteria rows", step="generation")

    return json.dumps(rows, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Sync wrapper and BaseGenerator
# ---------------------------------------------------------------------------

def generate_json_tot_dfs(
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


class TotDfsGenerator(_BaseGenerator):
    """Tree-of-Thought DFS generator with DPTS adaptive Early Stop / Deep Seek thresholds."""

    def generate(self, inp: GeneratorInput) -> str:
        if inp.chunks is None and inp.verified is None:
            raise ValueError("TotDfsGenerator requires either chunks or verified pairs.")
        return generate_json_tot_dfs(
            prompt=inp.prompt,
            sector=inp.sector,
            chunks=inp.chunks,
            web_raw=inp.web_raw,
            verified=inp.verified,
            run_dir=inp.run_dir,
        )

    async def async_generate(self, inp: GeneratorInput) -> str:
        if inp.chunks is None and inp.verified is None:
            raise ValueError("TotDfsGenerator requires either chunks or verified pairs.")
        return await _generate_async(
            prompt=inp.prompt,
            sector=inp.sector,
            chunks=inp.chunks,
            web_raw=inp.web_raw,
            verified=inp.verified,
            run_dir=inp.run_dir,
        )
