"""Dev/admin endpoint that runs a full thesis experiment in one shot.

`POST /api/experiments/run` takes a JSON config, kicks off generation,
runs evaluation against the just-generated rows, and returns a ZIP
bundle containing generated-criteria.json, evaluation.json, all run
artifacts (tot_tree HTML, prompts, debug dumps), and a manifest.

Synchronous: the request blocks until both pipelines finish. Use a
client with a long read timeout (the underlying RAG call timeout is
3600 s — see services/rag_pipeline.py).
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_admin
from app.models.analysis import (
    Analysis,
    AnalysisInput,
    AnalysisOutput,
    AnalysisOutputRow,
    EvaluationRun,
)
from app.models.user import User
from app.services import event_store
from app.services.evaluation import (
    compute_chunk_stats,
    compute_jaccard_overlap,
    compute_length_stats,
    compute_ttr_stats,
    run_evaluation_pipeline,
)
from app.services.experiment_bundle import build_experiment_zip
from app.services.pipeline_runner import run_pipeline_sync

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["experiments"])


class ExperimentRunRequest(BaseModel):
    prompt_template_id: str
    evaluation_model: str | None = None
    name: str | None = None
    sector_id: str | None = None
    model_id: str | None = None
    config: dict[str, Any] | None = None
    notes: str | None = None
    input_notes: str | None = None


def _safe_filename(name: str) -> str:
    """Make a string safe for use in a Content-Disposition filename."""
    keep = []
    for ch in name:
        if ch.isalnum() or ch in ("-", "_", "."):
            keep.append(ch)
        elif ch.isspace():
            keep.append("_")
    return "".join(keep) or "experiment"


@router.post("/experiments/run")
def run_experiment(
    body: ExperimentRunRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from app.models.user_prompt_template import UserPromptTemplate
    from app.models.sector import Sector

    user_template = (
        db.query(UserPromptTemplate)
        .filter_by(user_id=admin.id, template_id=body.prompt_template_id)
        .first()
    )
    if not user_template:
        return JSONResponse(
            status_code=404,
            content={"status": "error", "message": "Prompt template not found"},
        )

    now = datetime.utcnow()
    analysis_name = body.name or f"Experiment {now.isoformat()}"

    analysis = Analysis(
        user_id=admin.id,
        name=analysis_name,
        status="running",
        notes=body.notes,
        started_at=now,
    )
    db.add(analysis)
    db.flush()

    db.add(
        AnalysisInput(
            analysis_id=analysis.id,
            model_id=body.model_id,
            sector_id=body.sector_id,
            prompt_template_id=body.prompt_template_id,
            config_json=body.config,
            notes=body.input_notes,
        )
    )

    output = AnalysisOutput(
        analysis_id=analysis.id,
        status="pending",
        is_active=True,
        generated_at=now,
    )
    db.add(output)
    db.flush()
    db.commit()

    # Open an event store queue so the existing SSE consumer (if any monitors
    # this experiment) keeps working; we close it in `finally` regardless.
    event_store.create(analysis.id)

    raw_overrides = {
        k: v
        for k, v in ((body.config or {}).get("overrides") or {}).items()
        if v is not None
    }
    skip_rag = bool(raw_overrides.pop("skip_rag", False))
    overrides = raw_overrides

    prompt_text = user_template.text
    if "{{SECTOR}}" in prompt_text and body.sector_id:
        sector = db.get(Sector, body.sector_id)
        sector_name = sector.name if sector else body.sector_id
        prompt_text = prompt_text.replace("{{SECTOR}}", sector_name)

    try:
        # ── Generation ───────────────────────────────────────────────────────
        try:
            run_pipeline_sync(
                db=db,
                analysis_id=analysis.id,
                output_id=output.id,
                prompt_text=prompt_text,
                sector_id=body.sector_id,
                overrides=overrides,
                doclist=[],
                skip_rag=skip_rag,
            )
        except Exception as exc:
            db.rollback()
            analysis = db.get(Analysis, analysis.id)
            output = db.get(AnalysisOutput, output.id)
            if analysis:
                analysis.status = "failed"
            if output:
                output.status = "failed"
            db.commit()
            logger.error("Experiment generation failed for analysis %s: %s", analysis.id, exc)
            return JSONResponse(
                status_code=502,
                content={
                    "status": "error",
                    "message": f"Generation failed: {exc}",
                    "analysisId": analysis.id if analysis else None,
                },
            )

        db.refresh(analysis)
        db.refresh(output)

        rows = (
            db.query(AnalysisOutputRow)
            .filter_by(output_id=output.id)
            .filter(AnalysisOutputRow.status != "declined")
            .order_by(AnalysisOutputRow.order_index)
            .all()
        )
        if not rows:
            return JSONResponse(
                status_code=502,
                content={
                    "status": "error",
                    "message": "Generation produced no rows; nothing to evaluate.",
                    "analysisId": analysis.id,
                },
            )

        # ── Evaluation ───────────────────────────────────────────────────────
        try:
            evaluation_result = run_evaluation_pipeline(
                analysis.id, body.evaluation_model, rows
            )
        except TimeoutError:
            return JSONResponse(
                status_code=504,
                content={
                    "status": "error",
                    "message": "Evaluation request timed out",
                    "analysisId": analysis.id,
                },
            )
        except Exception as exc:
            logger.error("Evaluation failed for analysis %s: %s", analysis.id, exc)
            return JSONResponse(
                status_code=502,
                content={
                    "status": "error",
                    "message": f"Evaluation failed: {exc}",
                    "analysisId": analysis.id,
                },
            )

        # Persist evaluation run alongside the analysis, like analyses.run_evaluation.
        # Store the full dict shape ({evaluation_result, table_similarity}) so the
        # persisted run matches the UI /evaluate flow and keeps the table-diversity
        # score (table_similarity) instead of dropping it.
        evaluation_payload = evaluation_result.get("evaluation_result")
        if evaluation_payload is not None:
            try:
                db.add(
                    EvaluationRun(
                        analysis_id=analysis.id,
                        output_id=output.id,
                        model=body.evaluation_model,
                        result_json={
                            "evaluation_result": evaluation_payload,
                            "table_similarity": evaluation_result.get("table_similarity"),
                        },
                    )
                )
                db.commit()
            except Exception as exc:
                logger.warning(
                    "Failed to persist evaluation run for analysis %s: %s",
                    analysis.id,
                    exc,
                )
                db.rollback()

        metrics = {
            "chunkStats": compute_chunk_stats(rows),
            "lengthStats": compute_length_stats(rows),
            "ttrStats": compute_ttr_stats(rows),
            "jaccardStats": compute_jaccard_overlap(rows),
        }

        token_usage = (output.meta_json or {}).get("token_usage")

        # ── Bundle ───────────────────────────────────────────────────────────
        zip_bytes = build_experiment_zip(
            analysis=analysis,
            output=output,
            rows=rows,
            evaluation_result=evaluation_result,
            metrics=metrics,
            token_usage=token_usage,
            config=body.config,
            sector_id=body.sector_id,
            model_id=body.model_id,
            evaluation_model=body.evaluation_model,
            notes=body.notes,
        )

        filename = f"experiment-{analysis.id}-{_safe_filename(analysis.name)}.zip"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Experiment-Analysis-Id": str(analysis.id),
                "X-Experiment-Run-Id": (output.meta_json or {}).get("run_id") or "",
            },
        )
    finally:
        event_store.close(analysis.id)
