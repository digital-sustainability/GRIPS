"""Standalone-HTML tree visualisations for ToT-BFS and Reverse-ToT generators.

Produces a single .html file with collapsible <details>/<summary> nodes —
zero external dependencies, no JavaScript required.
"""

from __future__ import annotations

import html as _html

# ---------------------------------------------------------------------------
# CSS (inlined into every produced file)
# ---------------------------------------------------------------------------

_CSS = """
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 14px;
    line-height: 1.6;
    color: #1a1a1a;
    background: #f8f9fa;
    padding: 24px 32px;
}

h1 {
    font-size: 1.2rem;
    font-weight: 700;
    margin-bottom: 20px;
    color: #0f172a;
}

details {
    margin-left: 18px;
    border-left: 2px solid #cbd5e1;
    padding-left: 12px;
    margin-bottom: 4px;
}

details > summary {
    cursor: pointer;
    padding: 3px 6px;
    border-radius: 4px;
    user-select: none;
    list-style: none;
    display: flex;
    align-items: baseline;
    gap: 6px;
    flex-wrap: wrap;
}

details > summary::-webkit-details-marker { display: none; }

details > summary::before {
    content: "▶";
    font-size: 9px;
    color: #94a3b8;
    transition: transform 0.12s;
    flex-shrink: 0;
    margin-right: 2px;
}

details[open] > summary::before { transform: rotate(90deg); }

details > summary:hover { background: #e2e8f0; }

.node-body { margin-top: 4px; }

.lvl-root { border-left-color: #6366f1; }
.lvl-1    { border-left-color: #0ea5e9; }
.lvl-2    { border-left-color: #10b981; }
.lvl-3    { border-left-color: #f59e0b; }

.badge {
    display: inline-block;
    padding: 0 7px;
    border-radius: 9999px;
    font-size: 11px;
    font-weight: 600;
    white-space: nowrap;
    line-height: 18px;
}
.badge-good    { background: #dcfce7; color: #166534; }
.badge-mid     { background: #fef9c3; color: #854d0e; }
.badge-bad     { background: #fee2e2; color: #991b1b; }
.badge-blue    { background: #e0e7ff; color: #3730a3; }
.badge-beam    { background: #f0fdf4; color: #15803d; border: 1px solid #86efac; }
.badge-info    { background: #f1f5f9; color: #475569; }
.badge-exploit    { background: #ede9fe; color: #5b21b6; }
.badge-explore    { background: #fff7ed; color: #c2410c; }
.badge-stop       { background: #f1f5f9; color: #94a3b8; }
.badge-deep-seek  { background: #ecfdf5; color: #065f46; border: 1px solid #6ee7b7; }
.badge-early-stop { background: #fff1f2; color: #9f1239; border: 1px solid #fda4af; }
.badge-threshold  { background: #f0f9ff; color: #0369a1; font-family: monospace; }
.badge-retry      { background: #fef3c7; color: #92400e; }

.crit-stopped { opacity: 0.45; }
.crit-stopped summary { color: #94a3b8; }

.crit-text { font-style: italic; color: #334155; }

.selected-marker { color: #059669; font-weight: 700; margin-right: 2px; }
.rejected-marker { color: #94a3b8; margin-right: 2px; }

.triplet-selected { border-left-color: #10b981; }
.triplet-rejected { opacity: 0.45; }
.proposal-selected { border-left-color: #10b981; }
.proposal-rejected { opacity: 0.45; }

.amb-grid {
    display: grid;
    grid-template-columns: 90px 1fr;
    gap: 2px 8px;
    margin: 6px 0 2px 20px;
    font-size: 13px;
}
.amb-label { color: #64748b; font-weight: 600; }
.amb-value { color: #1e293b; }
.amb-empty { color: #94a3b8; font-style: italic; }

footer { margin-top: 20px; color: #64748b; font-size: 13px; }
"""

# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _e(text: str) -> str:
    return _html.escape(str(text))


def _mode_badge(mode: str) -> str:
    labels = {"exploit": "EXPLOIT", "explore": "EXPLORE", "stop": "STOP"}
    cls = {"exploit": "badge-exploit", "explore": "badge-explore", "stop": "badge-stop"}
    label = labels.get(mode, mode.upper())
    css = cls.get(mode, "badge-info")
    return f'<span class="badge {css}">{label}</span>'


def _score_badge(score: float, denom: float = 10.0) -> str:
    ratio = score / denom if denom else 0.0
    cls = "badge-good" if ratio >= 0.7 else ("badge-mid" if ratio >= 0.4 else "badge-bad")
    return f'<span class="badge {cls}">{score:.1f}/{denom:.0f}</span>'


def _details(
    summary_html: str,
    body_html: str,
    *,
    open_: bool = False,
    lvl: str = "",
) -> str:
    open_attr = " open" if open_ else ""
    cls_attr = f' class="{lvl}"' if lvl else ""
    return (
        f"<details{open_attr}{cls_attr}>"
        f"<summary>{summary_html}</summary>"
        f'<div class="node-body">{body_html}</div>'
        f"</details>"
    )


def _amb_grid(basis: str, gute: str, vorbild: str) -> str:
    def _row(label: str, val: str) -> str:
        v = f'<span class="amb-value">{_e(val)}</span>' if val else '<span class="amb-empty">[leer]</span>'
        return f'<span class="amb-label">{label}</span>{v}'

    return (
        '<div class="amb-grid">'
        + _row("Basis", basis)
        + _row("Gute Praxis", gute)
        + _row("Vorbild", vorbild)
        + "</div>"
    )


def _wrap_html(title: str, body: str) -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="de">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{_e(title)}</title>\n"
        f"  <style>{_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        f"  <h1>{_e(title)}</h1>\n"
        f"  {body}\n"
        "</body>\n"
        "</html>"
    )


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _triplets_body(k: dict) -> str:
    """Render all _all_triplets for a criterion as nested <details>, or fall back to the selected grid."""
    all_triplets = k.get("_all_triplets", [])
    if not all_triplets:
        return _amb_grid(
            k.get("ambitionsniveauBasis", "") or "",
            k.get("ambitionsniveauGutePraxis", "") or "",
            k.get("ambitionsniveauVorbild", "") or "",
        )
    nodes = ""
    for ti, tc in enumerate(all_triplets):
        t_score   = tc["score"]
        t_sel     = tc["selected"]
        t         = tc["triplet"]
        s_badge   = _score_badge(t_score) if t_score is not None else '<span class="badge badge-info">n/a</span>'
        marker    = "✓" if t_sel else "✗"
        m_cls     = "selected-marker" if t_sel else "rejected-marker"
        t_summary = f'<span class="{m_cls}">{marker}</span> Triplet {ti + 1} {s_badge}'
        t_body    = _amb_grid(
            t.get("ambitionsniveauBasis", "") or "",
            t.get("ambitionsniveauGutePraxis", "") or "",
            t.get("ambitionsniveauVorbild", "") or "",
        )
        t_cls  = "lvl-3 triplet-selected" if t_sel else "lvl-3 triplet-rejected"
        nodes += _details(t_summary, t_body, open_=t_sel, lvl=t_cls)
    return nodes


# ---------------------------------------------------------------------------
# BFS tree
# ---------------------------------------------------------------------------


def build_bfs_tree_html(
    l1_candidates_info: list[tuple[list[dict], int]],
    beam: list,
    n_votes: int,
    k_amb: int,
) -> str:
    """Standalone HTML for the ToT-BFS search tree."""
    beam_area_name_sets = [
        frozenset(area["name"] for area in state.focus_areas)
        for state in beam
    ]

    # ── Level 1: Handlungsfelder candidates ──────────────────────────────────
    l1_nodes = ""
    for rank, (area_set, votes) in enumerate(l1_candidates_info, start=1):
        area_names = [area["name"] for area in area_set]
        is_beam = frozenset(area_names) in beam_area_name_sets
        badges = (
            f'<span class="badge badge-blue">votes: {votes}/{n_votes}</span>'
            + (' <span class="badge badge-beam">BEAM</span>' if is_beam else "")
        )
        rows = ""
        for area in area_set:
            desc = area.get("beschreibung", "")
            rows += (
                f'<div style="font-size:13px;margin-left:20px;padding:2px 0;">'
                f'<strong>{_e(area["name"])}</strong>'
                + (f': <span class="crit-text">{_e(desc[:120])}{"…" if len(desc) > 120 else ""}</span>' if desc else "")
                + "</div>"
            )
        l1_nodes += _details(f"Candidate {rank} {badges}", rows, open_=is_beam, lvl="lvl-1")

    l1_section = _details(
        f'<strong>Level 1: Handlungsfelder</strong>'
        f' <span class="badge badge-info">{len(l1_candidates_info)} candidates · {n_votes} votes</span>',
        l1_nodes,
        open_=True,
        lvl="lvl-root",
    )

    # ── Level 2 + 3: beam states → criteria + ambition ───────────────────────
    beam_nodes = ""
    for idx, state in enumerate(beam):
        area_by_id = {a["handlungsfeldId"]: a for a in state.focus_areas}
        by_area: dict[str, list[dict]] = {}
        for k in state.criteria:
            by_area.setdefault(k["handlungsfeldId"], []).append(k)

        # index stopped criteria by area for this beam state
        stopped_by_area: dict[str, list[dict]] = {}
        for k in getattr(state, "stopped_criteria", []):
            aid = k.get("handlungsfeldId", "")
            stopped_by_area.setdefault(aid, []).append(k)

        # Iterate all focus areas so HFs with only STOP criteria still render.
        area_nodes = ""
        for aid, area_meta in area_by_id.items():
            area_name = area_meta["name"]
            active = by_area.get(aid, [])
            stopped = stopped_by_area.get(aid, [])
            if not active and not stopped:
                continue
            crit_nodes = ""
            for k in active:
                score = k.get("_score") or 0.0
                amb   = k.get("_ambition_score")
                mode  = k.get("_mode", "exploit")
                text  = k.get("ausschreibungskriterium", "")
                trunc = _e(text[:100]) + ("…" if len(text) > 100 else "")
                amb_badge = (
                    _score_badge(amb)
                    if amb is not None
                    else '<span class="badge badge-info">ambition: n/a</span>'
                )
                crit_summary = (
                    f'{_e(k["kriteriumId"])} {_score_badge(score)} {_mode_badge(mode)} {amb_badge}'
                    f' <span class="crit-text">"{trunc}"</span>'
                )
                crit_nodes += _details(crit_summary, _triplets_body(k), open_=True, lvl="lvl-3")

            for k in stopped:
                score = k.get("_score") or 0.0
                text  = k.get("ausschreibungskriterium", "")
                trunc = _e(text[:100]) + ("…" if len(text) > 100 else "")
                crit_summary = (
                    f'{_score_badge(score)} {_mode_badge("stop")}'
                    f' <span class="crit-text">"{trunc}"</span>'
                )
                body = (
                    f'<div style="margin:4px 0 2px 20px;font-size:13px;color:#64748b;">'
                    f'[{_e(k.get("kategorieKriterium", "?"))}] {_e(text)}</div>'
                )
                crit_nodes += _details(crit_summary, body, lvl="lvl-3 crit-stopped")

            n_active = len(active)
            n_stopped = len(stopped)
            area_summary = (
                f'<strong>{_e(area_name)}</strong>'
                f' <span class="badge badge-info">{n_active} active</span>'
                + (f' <span class="badge badge-stop">{n_stopped} stopped</span>' if n_stopped else "")
            )
            area_nodes += _details(area_summary, crit_nodes, open_=True, lvl="lvl-2")

        state_summary = (
            f'<strong>Beam State {idx}</strong>'
            f' {_score_badge(state.score)}'
            f' <span class="badge badge-info">{len(state.criteria)} criteria</span>'
            + (' <span class="badge badge-beam">BEST</span>' if idx == 0 else "")
        )
        beam_nodes += _details(state_summary, area_nodes, open_=(idx == 0), lvl="lvl-root")

    l23_section = _details(
        "<strong>Level 2 + 3: Beam States → Criteria → Ambition</strong>",
        beam_nodes,
        open_=True,
        lvl="lvl-root",
    )

    best_score = beam[0].score if beam else 0.0
    footer = f'<footer>Best state: Beam State 0 · final score: {best_score:.1f}/10 · k_ambition: {k_amb}</footer>'

    return _wrap_html("ToT BFS Tree Visualization", l1_section + l23_section + footer)


# ---------------------------------------------------------------------------
# Reverse-ToT tree
# ---------------------------------------------------------------------------


def build_reverse_tot_tree_html(
    l1_candidates_info: list[tuple[list[dict], int]],
    beam: list,
    n_votes: int,
    k_hf: int,
) -> str:
    """Standalone HTML for the Reverse-ToT search tree."""
    beam_crit_sets = [
        frozenset(k.get("ausschreibungskriterium", "")[:80] for k in state.criteria)
        for state in beam
    ]

    # ── Level 1: Ausschreibungskriterien candidates ───────────────────────────
    l1_nodes = ""
    for rank, (crit_set, votes) in enumerate(l1_candidates_info, start=1):
        cand_repr = frozenset(k.get("ausschreibungskriterium", "")[:80] for k in crit_set)
        is_beam = cand_repr in beam_crit_sets

        badges = f'<span class="badge badge-blue">votes: {votes}/{n_votes}</span>'
        if is_beam:
            badges += ' <span class="badge badge-beam">BEAM</span>'
            # Criteria in beam states were scored in-place — same dict objects
            scored = [k for k in crit_set if k.get("_l1_score") is not None]
            n_exploit = sum(
                1 for k in scored
                if k.get("kriteriumId") and
                (getattr(k.get("_mode"), "value", k.get("_mode", "")) == "exploit")
            )
            n_explore = sum(
                1 for k in scored
                if k.get("kriteriumId") and
                (getattr(k.get("_mode"), "value", k.get("_mode", "")) == "explore")
            )
            n_filtered = sum(1 for k in scored if k.get("kriteriumId") is None)
            if scored:
                badges += (
                    f' <span class="badge badge-exploit">{n_exploit} exploit</span>'
                    f' <span class="badge badge-explore">{n_explore} explore</span>'
                    + (f' <span class="badge badge-stop">{n_filtered} filtered</span>' if n_filtered else "")
                )

        rows = ""
        for k in crit_set:
            text    = k.get("ausschreibungskriterium", "")
            trunc   = _e(text[:100]) + ("…" if len(text) > 100 else "")
            kat     = _e(k.get("kategorieKriterium", "?"))
            l1s     = k.get("_l1_score")
            mode    = k.get("_mode")
            kid     = k.get("kriteriumId")

            if l1s is not None:
                mode_str  = getattr(mode, "value", str(mode)) if mode else "exploit"
                kept      = kid is not None
                id_prefix = f'<strong>{_e(kid)}</strong> ' if kid else ""
                row_inner = (
                    f'[{kat}] {id_prefix}{_score_badge(l1s)} {_mode_badge(mode_str)}'
                    f' <span class="crit-text">{trunc}</span>'
                )
                style = (
                    "font-size:13px;margin-left:20px;padding:2px 0;"
                    + ("" if kept else "opacity:0.4;")
                )
                rows += f'<div style="{style}">{row_inner}</div>'
            else:
                rows += (
                    f'<div style="font-size:13px;margin-left:20px;color:#475569;padding:2px 0;">'
                    f'[{kat}] {trunc}</div>'
                )

        l1_nodes += _details(f"Candidate {rank} {badges}", rows, open_=is_beam, lvl="lvl-1")

    l1_section = _details(
        f'<strong>Level 1: Ausschreibungskriterien</strong>'
        f' <span class="badge badge-info">{len(l1_candidates_info)} candidates · {n_votes} votes</span>',
        l1_nodes,
        open_=True,
        lvl="lvl-root",
    )

    # ── Level 2: Ambitionsniveaus ─────────────────────────────────────────────
    l2_nodes = ""
    for idx, state in enumerate(beam):
        crit_nodes = ""

        for k in state.criteria:
            amb      = k.get("_ambition_score")
            l1s      = k.get("_l1_score")
            mode     = k.get("_mode", "exploit")
            text     = k.get("ausschreibungskriterium", "")
            trunc    = _e(text[:100]) + ("…" if len(text) > 100 else "")
            l1_badge = _score_badge(l1s) if l1s is not None else ""
            amb_badge = (
                _score_badge(amb)
                if amb is not None
                else '<span class="badge badge-info">ambition: n/a</span>'
            )
            mode_str = mode.value if hasattr(mode, "value") else str(mode)
            crit_summary = (
                f'{_e(k["kriteriumId"])} {l1_badge} {_mode_badge(mode_str)} {amb_badge}'
                f' <span class="crit-text">"{trunc}"</span>'
            )
            crit_nodes += _details(crit_summary, _triplets_body(k), open_=True, lvl="lvl-3")

        # L2→L3 stopped criteria (also show their triplets)
        for k in getattr(state, "stopped_criteria", []):
            amb   = k.get("_ambition_score")
            text  = k.get("ausschreibungskriterium", "")
            trunc = _e(text[:100]) + ("…" if len(text) > 100 else "")
            amb_badge = _score_badge(amb) if amb is not None else ""
            crit_summary = (
                f'{amb_badge} {_mode_badge("stop")}'
                f' <span class="crit-text">"{trunc}"</span>'
            )
            crit_nodes += _details(crit_summary, _triplets_body(k), lvl="lvl-3 crit-stopped")

        # L1 score-filtered criteria (no triplets — never reached L2)
        for k in getattr(state, "l1_stopped_criteria", []):
            l1s   = k.get("_l1_score")
            text  = k.get("ausschreibungskriterium", "")
            trunc = _e(text[:100]) + ("…" if len(text) > 100 else "")
            l1_badge = _score_badge(l1s) if l1s is not None else ""
            crit_summary = (
                f'{l1_badge} {_mode_badge("stop")}'
                f' <span class="badge badge-info">L1-filtered</span>'
                f' <span class="crit-text">"{trunc}"</span>'
            )
            crit_nodes += _details(crit_summary, "", lvl="lvl-3 crit-stopped")

        n_l2_stopped = len(getattr(state, "stopped_criteria", []))
        n_l1_stopped = len(getattr(state, "l1_stopped_criteria", []))
        state_summary = (
            f'<strong>Beam State {idx}</strong>'
            f' <span class="badge badge-info">{len(state.criteria)} surviving</span>'
            + (f' <span class="badge badge-stop">{n_l2_stopped} L2-stopped</span>' if n_l2_stopped else "")
            + (f' <span class="badge badge-stop">{n_l1_stopped} L1-filtered</span>' if n_l1_stopped else "")
            + (' <span class="badge badge-beam">BEST</span>' if idx == 0 else "")
        )
        l2_nodes += _details(state_summary, crit_nodes, open_=(idx == 0), lvl="lvl-2")

    l2_section = _details(
        "<strong>Level 2: Ambitionsniveaus + Classification</strong>",
        l2_nodes,
        open_=True,
        lvl="lvl-root",
    )

    # ── Level 3: Handlungsfelder ──────────────────────────────────────────────
    l3_nodes = ""
    for idx, state in enumerate(beam):
        criteria_lookup = {k["kriteriumId"]: k for k in state.criteria}
        proposals = getattr(state, "l3_grouping_proposals", [])

        if proposals:
            prop_nodes = ""
            for pi, prop in enumerate(proposals):
                grouping = prop["grouping"]
                p_score  = prop["score"]
                p_sel    = prop["selected"]
                s_badge  = _score_badge(p_score) if p_score is not None else ""
                marker   = "✓" if p_sel else "✗"
                m_cls    = "selected-marker" if p_sel else "rejected-marker"

                hf_nodes = ""
                for hf_def in grouping:
                    if not isinstance(hf_def, dict):
                        hf_def = {"name": str(hf_def), "kriterium_ids": [], "beschreibung": ""}
                    kids     = hf_def.get("kriterium_ids", [])
                    kid_rows = ""
                    for kid in kids:
                        k_data = criteria_lookup.get(kid, {})
                        k_text = k_data.get("ausschreibungskriterium", "")
                        k_mode = k_data.get("_mode", "")
                        mode_s = k_mode.value if hasattr(k_mode, "value") else str(k_mode)
                        kid_rows += (
                            f'<div style="font-size:12px;margin-left:20px;color:#334155;padding:2px 0;">'
                            f'<strong>{_e(kid)}</strong>'
                            + (f' {_mode_badge(mode_s)}' if mode_s else "")
                            + f': <span class="crit-text">{_e(k_text[:120])}{"…" if len(k_text) > 120 else ""}</span>'
                            f'</div>'
                        )
                    b = hf_def.get("beschreibung", "")
                    hf_summary = (
                        f'<strong>{_e(hf_def.get("name", "?"))}</strong>'
                        f' <span class="badge badge-info">{len(kids)} criteria</span>'
                        f' <span class="crit-text">— {_e(b[:80])}{"…" if len(b) > 80 else ""}</span>'
                    )
                    hf_nodes += _details(hf_summary, kid_rows, open_=p_sel, lvl="lvl-3")

                p_cls     = "lvl-2 proposal-selected" if p_sel else "lvl-2 proposal-rejected"
                p_summary = (
                    f'<span class="{m_cls}">{marker}</span>'
                    f' <strong>Proposal {pi + 1}</strong> {s_badge}'
                    f' <span class="badge badge-info">{len(grouping)} HFs</span>'
                    + (' <span class="badge badge-beam">SELECTED</span>' if p_sel else "")
                )
                prop_nodes += _details(p_summary, hf_nodes, open_=p_sel, lvl=p_cls)
            hf_section = prop_nodes
        else:
            # Fallback: no proposal data — show selected HFs from focus_areas
            hf_section = ""
            for hf in state.focus_areas:
                crits_in_hf = [k for k in state.criteria if k.get("handlungsfeldId") == hf["handlungsfeldId"]]
                group_mode  = crits_in_hf[0].get("_group_mode", "exploit") if crits_in_hf else "exploit"
                mode_str    = group_mode.value if hasattr(group_mode, "value") else str(group_mode)
                crit_rows   = "".join(
                    f'<div style="font-size:13px;margin-left:20px;color:#334155;">'
                    f'{_e(k["kriteriumId"])}'
                    + (f' {_score_badge(k["_hf_score"])}' if k.get("_hf_score") is not None else "")
                    + "</div>"
                    for k in crits_in_hf
                )
                b       = hf.get("beschreibung", "")
                trunc_b = _e(b[:80]) + ("…" if len(b) > 80 else "")
                hf_summary = (
                    f'{_e(hf["handlungsfeldId"])} {_mode_badge(mode_str)} <strong>{_e(hf["name"])}</strong>'
                    f' <span class="crit-text">— {trunc_b}</span>'
                )
                hf_section += _details(hf_summary, crit_rows, lvl="lvl-2")

        state_summary = (
            f'<strong>Beam State {idx}</strong>'
            f' <span class="badge badge-info">{len(state.focus_areas)} Handlungsfelder</span>'
            + (' <span class="badge badge-beam">BEST</span>' if idx == 0 else "")
        )
        l3_nodes += _details(state_summary, hf_section, open_=(idx == 0), lvl="lvl-1")

    l3_section = _details(
        f'<strong>Level 3: Handlungsfelder</strong>'
        f' <span class="badge badge-info">{k_hf} grouping proposals</span>',
        l3_nodes,
        open_=True,
        lvl="lvl-root",
    )

    best_score = beam[0].score if beam else 0.0
    footer = f'<footer>Best state: Beam State 0 · L1 score: {best_score:.1f}/10 · k_hf: {k_hf}</footer>'

    return _wrap_html(
        "Reverse-ToT BFS Tree Visualization",
        l1_section + l2_section + l3_section + footer,
    )


# ---------------------------------------------------------------------------
# DFS tree
# ---------------------------------------------------------------------------


def build_dfs_tree_html(
    state: object,
    hf_snapshots: list[dict],
    k_amb: int,
    l2_thresholds: object,
    l3_thresholds: object,
) -> str:
    """Standalone HTML for the ToT-DFS search tree.

    The key DFS-specific elements rendered here:
    - Per-HF adaptive threshold snapshot (θes / θds at the time each HF was entered)
    - Threshold drift indicator showing how thresholds tightened across HFs
    - Deep Seek badge on EXPLORE criteria promoted by a high first-triplet score
    - Early Stop badge on EXPLORE criteria whose first triplet fell below θes
    - HF retry badge when the backtrack mechanism fired
    """
    snap_by_id = {s["hf_id"]: s for s in hf_snapshots}
    criteria_by_area: dict[str, list] = {}
    for k in state.criteria:
        criteria_by_area.setdefault(k["handlungsfeldId"], []).append(k)
    stopped_by_area: dict[str, list] = {}
    for k in getattr(state, "stopped_criteria", []):
        stopped_by_area.setdefault(k.get("handlungsfeldId", ""), []).append(k)

    def _threshold_badges(snap: dict) -> str:
        es = snap.get("l2_theta_es", 0.0)
        ds = snap.get("l2_theta_ds", 0.0)
        return (
            f'<span class="badge badge-threshold">θes={es:.2f}</span> '
            f'<span class="badge badge-threshold">θds={ds:.2f}</span>'
        )

    def _l3_event_badge(k: dict) -> str:
        if k.get("_l3_deep_seeked"):
            return '<span class="badge badge-deep-seek">Deep Seek ↑</span> '
        if k.get("_l3_early_stopped"):
            return '<span class="badge badge-early-stop">Early Stop ✗</span> '
        return ""

    # ── Level 1: Handlungsfelder (flat list — single call, no candidates) ────
    l1_rows = ""
    for area in state.focus_areas:
        desc = area.get("beschreibung", "")
        snap = snap_by_id.get(area["handlungsfeldId"], {})
        l1_rows += (
            f'<div style="font-size:13px;margin-left:20px;padding:3px 0;">'
            f'<strong>{_e(area["handlungsfeldId"])}: {_e(area["name"])}</strong>'
            + (f' — <span class="crit-text">{_e(desc[:120])}{"…" if len(desc) > 120 else ""}</span>' if desc else "")
            + f' {_threshold_badges(snap)}'
            + (f' <span class="badge badge-retry">{snap["retries"]} retr{"y" if snap["retries"] == 1 else "ies"}</span>' if snap.get("retries") else "")
            + "</div>"
        )

    l1_section = _details(
        f'<strong>Level 1: Handlungsfelder</strong>'
        f' <span class="badge badge-info">{len(state.focus_areas)} HFs · single call · no voting</span>',
        l1_rows,
        open_=True,
        lvl="lvl-root",
    )

    # ── Level 2+3: Sequential DFS traversal ──────────────────────────────────
    hf_nodes = ""
    for area in state.focus_areas:
        aid = area["handlungsfeldId"]
        active = criteria_by_area.get(aid, [])
        stopped = stopped_by_area.get(aid, [])
        snap = snap_by_id.get(aid, {})

        crit_nodes = ""

        # Active (EXPLOIT / EXPLORE) criteria
        for k in active:
            l2_score = k.get("_score") or 0.0
            amb      = k.get("_ambition_score")
            mode     = k.get("_mode", "exploit")
            mode_str = mode.value if hasattr(mode, "value") else str(mode)
            text     = k.get("ausschreibungskriterium", "")
            trunc    = _e(text[:100]) + ("…" if len(text) > 100 else "")

            amb_badge = (
                _score_badge(amb)
                if amb is not None
                else '<span class="badge badge-info">ambition: n/a</span>'
            )
            l3_event = _l3_event_badge(k)
            crit_summary = (
                f'{_e(k["kriteriumId"])} {_score_badge(l2_score)} {_mode_badge(mode_str)} '
                f'{l3_event}{amb_badge}'
                f' <span class="crit-text">"{trunc}"</span>'
            )
            crit_nodes += _details(crit_summary, _triplets_body(k), open_=True, lvl="lvl-3")

        # L2-stopped criteria
        for k in stopped:
            l2_score = k.get("_score") or 0.0
            text     = k.get("ausschreibungskriterium", "")
            trunc    = _e(text[:100]) + ("…" if len(text) > 100 else "")
            crit_summary = (
                f'{_score_badge(l2_score)} {_mode_badge("stop")}'
                f' <span class="crit-text">"{trunc}"</span>'
            )
            body = (
                f'<div style="margin:4px 0 2px 20px;font-size:13px;color:#64748b;">'
                f'[{_e(k.get("kategorieKriterium", "?"))}] {_e(text)}</div>'
            )
            crit_nodes += _details(crit_summary, body, lvl="lvl-3 crit-stopped")

        n_exploit    = sum(1 for k in active if (k.get("_mode", "exploit").value if hasattr(k.get("_mode"), "value") else str(k.get("_mode", "exploit"))) == "exploit")
        n_explore    = sum(1 for k in active if (k.get("_mode", "exploit").value if hasattr(k.get("_mode"), "value") else str(k.get("_mode", "exploit"))) == "explore")
        n_deep_seek  = sum(1 for k in active if k.get("_l3_deep_seeked"))
        n_early_stop = sum(1 for k in active if k.get("_l3_early_stopped"))
        n_stopped    = len(stopped)

        # Per-HF rate diagnostics: fraction of total candidates that landed in each mode.
        # Useful for threshold tuning — low EXPLORE rate signals the band is too narrow.
        n_total      = len(active) + n_stopped
        explore_rate = (n_explore / n_total * 100) if n_total else 0.0
        band_width   = snap.get("l2_theta_ds", 0.0) - snap.get("l2_theta_es", 0.0)

        hf_summary = (
            f'<strong>{_e(aid)}: {_e(area["name"])}</strong>'
            f' {_threshold_badges(snap)}'
            f' <span class="badge badge-info">band={band_width:.2f}</span>'
            f' <span class="badge badge-info">EXPLORE rate {explore_rate:.0f}%</span>'
            f' <span class="badge badge-info">{len(active)} active</span>'
            + (f' <span class="badge badge-stop">{n_stopped} L2-stopped</span>' if n_stopped else "")
            + (f' <span class="badge badge-exploit">{n_exploit} exploit</span>' if n_exploit else "")
            + (f' <span class="badge badge-explore">{n_explore} explore</span>' if n_explore else "")
            + (f' <span class="badge badge-deep-seek">{n_deep_seek} deep-seek</span>' if n_deep_seek else "")
            + (f' <span class="badge badge-early-stop">{n_early_stop} L3-early-stop</span>' if n_early_stop else "")
            + (f' <span class="badge badge-retry">{snap["retries"]} retr{"y" if snap["retries"] == 1 else "ies"}</span>' if snap.get("retries") else "")
        )
        hf_nodes += _details(hf_summary, crit_nodes, open_=True, lvl="lvl-1")

    l23_section = _details(
        '<strong>Level 2+3: Sequential DFS Traversal</strong>'
        ' <span class="badge badge-info">HFs processed one at a time · thresholds adapt between HFs</span>',
        hf_nodes,
        open_=True,
        lvl="lvl-root",
    )

    # ── Threshold drift summary ───────────────────────────────────────────────
    if hf_snapshots:
        first, last = hf_snapshots[0], hf_snapshots[-1]
        drift_rows = (
            f'<div style="font-size:13px;padding:4px 0 2px 20px;">'
            f'<strong>L2 θes drift:</strong> {first["l2_theta_es"]:.2f} → {l2_thresholds.theta_es():.2f}'
            f'&nbsp;&nbsp;|&nbsp;&nbsp;'
            f'<strong>L2 θds drift:</strong> {first["l2_theta_ds"]:.2f} → {l2_thresholds.theta_ds():.2f}'
            f'&nbsp;&nbsp;|&nbsp;&nbsp;'
            f'<strong>observations:</strong> {l2_thresholds.t}'
            f'</div>'
            f'<div style="font-size:13px;padding:2px 0 2px 20px;">'
            f'<strong>L3 θes drift:</strong> {first["l3_theta_es"]:.2f} → {l3_thresholds.theta_es():.2f}'
            f'&nbsp;&nbsp;|&nbsp;&nbsp;'
            f'<strong>L3 θds drift:</strong> {first["l3_theta_ds"]:.2f} → {l3_thresholds.theta_ds():.2f}'
            f'&nbsp;&nbsp;|&nbsp;&nbsp;'
            f'<strong>observations:</strong> {l3_thresholds.t}'
            f'</div>'
        )
        per_hf_rows = ""
        for snap in hf_snapshots:
            per_hf_rows += (
                f'<div style="font-size:12px;margin-left:20px;padding:1px 0;font-family:monospace;">'
                f'{_e(snap["hf_id"])}: '
                f'L2(θes={snap["l2_theta_es"]:.2f}, θds={snap["l2_theta_ds"]:.2f}) '
                f'L3(θes={snap["l3_theta_es"]:.2f}, θds={snap["l3_theta_ds"]:.2f})'
                + (f' <span class="badge badge-retry">{snap["retries"]}x retry</span>' if snap.get("retries") else "")
                + '</div>'
            )
        drift_section = _details(
            '<strong>Adaptive Threshold Evolution</strong>'
            ' <span class="badge badge-info">DPTS Eq. 2 — θes: mean-based → max-based after t*</span>',
            drift_rows + per_hf_rows,
            open_=False,
            lvl="lvl-root",
        )
    else:
        drift_section = ""

    # ── Footer ────────────────────────────────────────────────────────────────
    total_active  = len(state.criteria)
    total_stopped = len(getattr(state, "stopped_criteria", []))
    n_deep_seek_total  = sum(1 for k in state.criteria if k.get("_l3_deep_seeked"))
    n_early_stop_total = sum(1 for k in state.criteria if k.get("_l3_early_stopped"))
    footer = (
        f'<footer>'
        f'{len(state.focus_areas)} HFs · {total_active} active criteria · {total_stopped} L2-stopped · '
        f'{n_deep_seek_total} Deep Seek · {n_early_stop_total} L3 Early Stop · k_ambition: {k_amb}'
        f'</footer>'
    )

    return _wrap_html(
        "ToT DFS Tree Visualization",
        l1_section + l23_section + drift_section + footer,
    )
