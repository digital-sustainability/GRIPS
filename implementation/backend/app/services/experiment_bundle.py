"""Bundles a completed experiment (generation + evaluation + run artifacts)
into a single ZIP archive for the thesis workflow.

The JSON shapes intentionally mirror what the frontend writes via its
"Download JSON" buttons so existing thesis tooling keeps working:

- generated-criteria.json         → GeneratedCriteriaTable.handleDownloadJSON
- labelstudio-criteria.json       → GeneratedCriteriaTable.handleDownloadLabelStudio
- labelstudio-handlungsfelder.json → GeneratedCriteriaTable.handleDownloadLabelStudio2
- evaluation.json                 → Evaluation.handleExportJson
"""

from __future__ import annotations

import io
import json
import logging
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

from app.config import settings
from app.models.analysis import Analysis, AnalysisOutput, AnalysisOutputRow

logger = logging.getLogger(__name__)


# Order matches the frontend COLUMNS array in GeneratedCriteriaTable.jsx so
# the exported JSON has the same key order thesis scripts already expect.
_CRITERIA_COLUMNS = [
    "handlungsfeldId",
    "handlungsfeld",
    "kriteriumId",
    "kategorieKriterium",
    "ausschreibungskriterium",
    "ambitionsniveauBasis",
    "ambitionsniveauGutePraxis",
    "ambitionsniveauVorbild",
    "quelle",
]

# Mirrors Evaluation.handleExportJson — keep in lockstep with the frontend.
_DIMENSION_KEYS = [
    "fachliche_korrektheit_relevanz",
    "vollstaendigkeit_beschreibung",
    "nachweisbarkeit_ueberpruefbarkeit",
    "sprachliche_formale_qualitaet",
    "faktenbasiertheit",
]
_EVAL_KNOWN_FIELDS = {"handlungsfeld_id", "kriterium_id", "bewertungen", "verbesserungsvorschlag"}


def _clean_rows_via_pipeline(rows_payload: list[dict]) -> list[dict]:
    """Strip 'Chunk xxxxxxx' markers via the RAG pipeline /clean-output endpoint.

    Mirrors the frontend's pre-download step. Falls back to the raw rows on
    any failure rather than blocking the export.
    """
    try:
        resp = requests.post(
            f"{settings.RAG_PIPELINE_URL}/clean-output",
            json=rows_payload,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        logger.warning("clean-output proxy failed during bundling; using raw rows: %s", exc)
        return rows_payload


def _build_generated_criteria_json(cleaned_rows: list[dict]) -> list[dict]:
    return [{col: row.get(col) for col in _CRITERIA_COLUMNS} for row in cleaned_rows]


def _fetch_chunk_meta(chunk_id: str) -> dict | None:
    """Fetch chunk metadata (source, page_number, source_type, url) from the RAG pipeline.

    Mirrors the frontend's per-chunk GET /api/chunks/{id}. Returns None on any failure.
    """
    try:
        resp = requests.get(f"{settings.RAG_PIPELINE_URL}/chunks/{chunk_id}", timeout=10)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        logger.warning("chunk metadata fetch failed for %s during bundling: %s", chunk_id, exc)
        return None


def _label_studio_pdf_path(source: str | None, page_number: Any) -> str | None:
    """Build the Label Studio local-files path for a PDF chunk.

    Mirrors buildLabelStudioPdfPath in GeneratedCriteriaTable.jsx: keep the path
    from `sector_documents` onward and append the page fragment.
    """
    if not source:
        return None
    idx = source.find("sector_documents")
    rel = source[idx:] if idx >= 0 else f"sector_documents/{source.split('/')[-1]}"
    page = f"#page={page_number}" if page_number is not None else ""
    return f"/data/local-files/?d={rel}{page}"


def _urls_to_html(urls: list[str]) -> str:
    """Render a list of URLs as clickable Label Studio HTML link blocks.

    Mirrors urlsToHtml in GeneratedCriteriaTable.jsx.
    """
    if not urls:
        return "<span></span>"
    return "".join(
        f"<a href='{u}' target='_blank' rel='noopener' "
        f"style='display:block;padding:0.6em 1em;margin-bottom:0.5em;"
        f"background:#fff;border:1px solid #ddd;border-radius:6px;"
        f"text-decoration:none;color:#2b6cb0;'>🔗{u.split('/')[-1]}</a>"
        for u in urls
    )


def _build_labelstudio_json(cleaned_rows: list[dict]) -> list[dict]:
    """Mirror GeneratedCriteriaTable.handleDownloadLabelStudio payload shape."""
    # Fetch metadata once per unique chunk id (shared across rows).
    all_ids = {cid for row in cleaned_rows for cid in (row.get("chunkIds") or [])}
    meta_cache: dict[str, dict] = {}
    for cid in all_ids:
        meta = _fetch_chunk_meta(cid)
        if meta is not None:
            meta_cache[cid] = meta

    items: list[dict] = []
    for i, row in enumerate(cleaned_rows):
        pdfs: list[str] = []
        urls: list[str] = []
        for cid in row.get("chunkIds") or []:
            meta = meta_cache.get(cid)
            if not meta:
                continue
            if meta.get("source_type") == "web":
                if meta.get("url"):
                    urls.append(meta["url"])
            else:
                path = _label_studio_pdf_path(meta.get("source"), meta.get("page_number"))
                if path:
                    pdfs.append(path)
        # dict.fromkeys preserves order while de-duplicating (matches JS [...new Set()]).
        pdfs = list(dict.fromkeys(pdfs))
        urls = list(dict.fromkeys(urls))
        items.append({
            "id": i + 1,
            "data": {
                "Handlungsfeld": row.get("handlungsfeld") or "",
                "Ausschreibungskriterium": row.get("ausschreibungskriterium") or "",
                "pdfs": pdfs,
                "urls": urls,
                "urls_html": _urls_to_html(urls),
            },
        })
    return items


def _build_labelstudio_handlungsfelder_json(cleaned_rows: list[dict]) -> list[dict]:
    """Mirror GeneratedCriteriaTable.handleDownloadLabelStudio2: distinct Handlungsfelder."""
    items: list[dict] = []
    seen: set[str] = set()
    for row in cleaned_rows:
        hf = (row.get("handlungsfeld") or "").strip()
        if not hf or hf in seen:
            continue
        seen.add(hf)
        items.append({"data": {"Handlungsfeld": hf}})
    return items


def _build_evaluation_json(
    *,
    analysis: Analysis,
    output: AnalysisOutput,
    evaluation_result: dict,
    metrics: dict,
    evaluation_model: str | None,
    token_usage: dict | None,
) -> dict:
    """Mirror Evaluation.handleExportJson payload shape."""
    results = (evaluation_result or {}).get("evaluation_result") or []

    all_scores: list[float] = []
    for row in results:
        bewertungen = row.get("bewertungen") or {}
        for k in _DIMENSION_KEYS:
            s = (bewertungen.get(k) or {}).get("score")
            if s is not None:
                all_scores.append(s)
    overall_mean = round(sum(all_scores) / len(all_scores), 2) if all_scores else None

    evaluation_results: list[dict] = []
    for row in results:
        bewertungen = row.get("bewertungen") or {}
        scores = [(bewertungen.get(k) or {}).get("score") for k in _DIMENSION_KEYS]
        scores = [s for s in scores if s is not None]
        avg = round(sum(scores) / len(scores), 2) if scores else None

        text_extra = {k: v for k, v in row.items() if k not in _EVAL_KNOWN_FIELDS}
        entry: dict[str, Any] = {
            "handlungsfeldId": row.get("handlungsfeld_id"),
            "kriteriumId": row.get("kriterium_id"),
            "averageScore": avg,
            "dimensions": {k: bewertungen.get(k) for k in _DIMENSION_KEYS},
            "verbesserungsvorschlag": row.get("verbesserungsvorschlag"),
        }
        if text_extra:
            entry["text"] = text_extra
        evaluation_results.append(entry)

    return {
        "exportedAt": datetime.utcnow().isoformat() + "Z",
        "analysisId": analysis.id,
        "model": evaluation_model,
        "totalCriteria": len(results),
        "overallMeanScore": overall_mean,
        "tableSimilarity": (evaluation_result or {}).get("table_similarity"),
        "tokenUsage": token_usage,
        "evaluationResults": evaluation_results,
        "metrics": metrics,
    }


def _add_run_artifacts(zf: zipfile.ZipFile, run_id: str | None) -> list[str]:
    """Copy every file under RAG_OUTPUTS_DIR/<run_id>/ into the ZIP at run-artifacts/.

    Returns the list of relative paths added (for the manifest).
    """
    if not run_id:
        return []

    run_root = Path(settings.RAG_OUTPUTS_DIR) / run_id
    if not run_root.is_dir():
        logger.warning("Run artifacts directory missing: %s", run_root)
        return []

    added: list[str] = []
    for path in sorted(run_root.rglob("*")):
        if not path.is_file():
            continue
        arcname = f"run-artifacts/{path.relative_to(run_root).as_posix()}"
        try:
            zf.write(path, arcname=arcname)
            added.append(arcname)
        except OSError as exc:
            logger.warning("Could not add %s to bundle: %s", path, exc)
    return added


def build_experiment_zip(
    *,
    analysis: Analysis,
    output: AnalysisOutput,
    rows: list[AnalysisOutputRow],
    evaluation_result: dict,
    metrics: dict,
    token_usage: dict | None,
    config: dict | None,
    sector_id: str | None,
    model_id: str | None,
    evaluation_model: str | None,
    notes: str | None,
) -> bytes:
    """Build the experiment ZIP. Returns the raw bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        # Clean rows once (strip "Chunk xxxx" markers) and reuse for both exports.
        cleaned_rows = _clean_rows_via_pipeline([r.to_dict() for r in rows])

        generated = _build_generated_criteria_json(cleaned_rows)
        zf.writestr("generated-criteria.json", json.dumps(generated, ensure_ascii=False, indent=2))

        labelstudio = _build_labelstudio_json(cleaned_rows)
        zf.writestr("labelstudio-criteria.json", json.dumps(labelstudio, ensure_ascii=False, indent=2))

        labelstudio_handlungsfelder = _build_labelstudio_handlungsfelder_json(cleaned_rows)
        zf.writestr(
            "labelstudio-handlungsfelder.json",
            json.dumps(labelstudio_handlungsfelder, ensure_ascii=False, indent=2),
        )

        evaluation_payload = _build_evaluation_json(
            analysis=analysis,
            output=output,
            evaluation_result=evaluation_result,
            metrics=metrics,
            evaluation_model=evaluation_model,
            token_usage=token_usage,
        )
        zf.writestr("evaluation.json", json.dumps(evaluation_payload, ensure_ascii=False, indent=2))

        meta = output.meta_json or {}
        run_id = meta.get("run_id")
        artifact_files = _add_run_artifacts(zf, run_id)

        manifest = {
            "experiment": {
                "analysisId": analysis.id,
                "name": analysis.name,
                "status": analysis.status,
                "notes": notes,
                "startedAt": analysis.started_at.isoformat() if analysis.started_at else None,
                "completedAt": analysis.completed_at.isoformat() if analysis.completed_at else None,
                "bundledAt": datetime.utcnow().isoformat() + "Z",
            },
            "generation": {
                "model": model_id,
                "sectorId": sector_id,
                "config": config,
                "runId": run_id,
                "rowCount": len(rows),
                "tokenUsage": token_usage,
            },
            "evaluation": {
                "model": evaluation_model,
                "criteriaScored": len((evaluation_result or {}).get("evaluation_result") or []),
            },
            "metrics": metrics,
            "artifacts": {
                "generatedCriteria": "generated-criteria.json",
                "labelStudio": "labelstudio-criteria.json",
                "labelStudioHandlungsfelder": "labelstudio-handlungsfelder.json",
                "evaluation": "evaluation.json",
                "runFiles": artifact_files,
            },
        }
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    return buf.getvalue()
