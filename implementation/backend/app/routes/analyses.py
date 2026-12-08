from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime
from typing import Any
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session, selectinload
from pydantic import BaseModel

from app.database import get_db
from app.dependencies import get_current_user_id
from app.services.pipeline_runner import run_pipeline_background
from app.models.analysis import Analysis, AnalysisDocument, AnalysisInput, AnalysisOutput, AnalysisOutputRow, EvaluationRun
from app.services.evaluation import (
    compute_chunk_stats,
    compute_jaccard_overlap,
    compute_length_stats,
    compute_ttr_stats,
    run_evaluation_pipeline,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["analyses"])


class AnalysisStartRequest(BaseModel):
    prompt_template_id: str
    name: str | None = None
    sector_id: str | None = None
    model_id: str | None = None
    config: dict[str, Any] | None = None
    notes: str | None = None
    input_notes: str | None = None


class AnalysisUpdateRequest(BaseModel):
    name: str | None = None
    notes: str | None = None
    model_id: str | None = None
    sector_id: str | None = None
    prompt_template_id: str | None = None
    config: dict[str, Any] | None = None
    input_notes: str | None = None


class EvaluationRunRequest(BaseModel):
    model: str | None = None


# ── Analyses CRUD ─────────────────────────────────────────────────────────────

@router.post("/analyses/start")
async def start_analysis(
    prompt_template_id: str = Form(...),
    name: str | None = Form(None),
    sector_id: str | None = Form(None),
    model_id: str | None = Form(None),
    config: str | None = Form(None),
    notes: str | None = Form(None),
    input_notes: str | None = Form(None),
    files: list[UploadFile] | None = File(default=None),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> JSONResponse:
    from app.models.user_prompt_template import UserPromptTemplate
    from app.models.sector import Sector

    user_template = db.query(UserPromptTemplate).filter_by(user_id=user_id, template_id=prompt_template_id).first()
    if not user_template:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Prompt template not found"})

    try:
        config_dict = json.loads(config) if config else None
    except json.JSONDecodeError:
        return JSONResponse(status_code=400, content={"status": "error", "message": "config must be valid JSON"})

    now = datetime.utcnow()
    analysis_name = name or f"Analysis {now.isoformat()}"

    analysis = Analysis(user_id=user_id, name=analysis_name, status="running", notes=notes, started_at=now)
    db.add(analysis)
    db.flush()

    analysis_input = AnalysisInput(
        analysis_id=analysis.id,
        model_id=model_id,
        sector_id=sector_id,
        prompt_template_id=prompt_template_id,
        config_json=config_dict,
        notes=input_notes,
    )
    db.add(analysis_input)

    output = AnalysisOutput(analysis_id=analysis.id, status="pending", is_active=True, generated_at=now)
    db.add(output)
    db.flush()
    db.commit()

    # Upload files to the RAG pipeline and record them
    doclist: list[str] = []
    files_list = files or []
    if files_list:
        from app.services.rag_pipeline import upload_document_to_pipeline
        for upload in files_list:
            file_bytes = await upload.read()
            pipeline_path = upload_document_to_pipeline(file_bytes, upload.filename)
            doclist.append(pipeline_path)
            db.add(AnalysisDocument(
                analysis_id=analysis.id,
                file_name=upload.filename,
                file_path=pipeline_path,
                mime_type=upload.content_type,
                size_bytes=len(file_bytes),
                source="user_upload",
            ))
        db.commit()

    from app.services import event_store
    event_store.create(analysis.id)

    raw_overrides = {
        k: v for k, v in ((config_dict or {}).get("overrides") or {}).items()
        if v is not None
    }
    skip_rag = bool(raw_overrides.pop("skip_rag", False))
    overrides = raw_overrides

    prompt_text = user_template.text
    if "{{SECTOR}}" in prompt_text and sector_id:
        sector = db.get(Sector, sector_id)
        sector_name = sector.name if sector else sector_id
        prompt_text = prompt_text.replace("{{SECTOR}}", sector_name)

    thread = threading.Thread(
        target=run_pipeline_background,
        args=(analysis.id, output.id, prompt_text, sector_id, overrides, doclist, skip_rag),
        daemon=True,
    )
    thread.start()

    return JSONResponse(status_code=201, content={
        "status": "success",
        "data": {
            "analysis": analysis.to_dict(include_relations=True),
            "output": output.to_dict(include_rows=True),
        },
    })


@router.get("/analyses")
def list_analyses(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    analyses = (
        db.query(Analysis)
        .filter_by(user_id=user_id)
        .options(selectinload(Analysis.outputs), selectinload(Analysis.evaluation_runs))
        .order_by(Analysis.created_at.desc())
        .all()
    )

    def serialize(a):
        active_output = next((o for o in a.outputs if o.is_active), None)
        return {
            **a.to_dict(include_relations=False),
            "active_output_id": active_output.id if active_output else None,
            "active_output_generated_at": active_output.generated_at.isoformat() if active_output and active_output.generated_at else None,
            "outputs_count": len(a.outputs),
            "has_evaluation": len(a.evaluation_runs) > 0,
        }

    return {"status": "success", "data": {"analyses": [serialize(a) for a in analyses]}}


@router.get("/analyses/cost-summary")
def get_cost_summary(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    outputs = (
        db.query(AnalysisOutput)
        .join(Analysis, Analysis.id == AnalysisOutput.analysis_id)
        .filter(Analysis.user_id == user_id)
        .all()
    )
    total = 0.0
    for o in outputs:
        cost = ((o.meta_json or {}).get("token_usage") or {}).get("cost_usd")
        if cost is not None:
            try:
                total += float(cost)
            except (TypeError, ValueError):
                logger.warning("Skipping non-numeric cost_usd in output %s: %r", o.id, cost)
    return {"status": "success", "data": {"total_cost_usd": round(total, 6)}}


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
    if analysis.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized to view this analysis"})

    active_output = next((o for o in analysis.outputs if o.is_active), None)
    return {
        "status": "success",
        "data": {
            "analysis": {
                **analysis.to_dict(include_relations=True),
                "active_output": active_output.to_dict(include_rows=True) if active_output else None,
            }
        },
    }


@router.patch("/analyses/{analysis_id}")
def update_analysis(analysis_id: int, body: AnalysisUpdateRequest, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    payload = body.model_dump(exclude_none=True)
    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
    if analysis.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized to update this analysis"})

    if "name" in payload:
        analysis.name = payload["name"]
    if "notes" in payload:
        analysis.notes = payload.get("notes")

    analysis_input = analysis.input
    if not analysis_input:
        analysis_input = AnalysisInput(
            analysis_id=analysis.id,
            model_id=payload.get("model_id"),
            sector_id=payload.get("sector_id"),
            prompt_template_id=payload.get("prompt_template_id"),
            config_json=payload.get("config"),
            notes=payload.get("input_notes"),
        )
        db.add(analysis_input)
    else:
        if "model_id" in payload:
            analysis_input.model_id = payload.get("model_id")
        if "sector_id" in payload:
            analysis_input.sector_id = payload.get("sector_id")
        if "prompt_template_id" in payload:
            analysis_input.prompt_template_id = payload.get("prompt_template_id")
        if "config" in payload:
            analysis_input.config_json = payload.get("config")
        if "input_notes" in payload:
            analysis_input.notes = payload.get("input_notes")

    db.commit()

    active_output = next((o for o in analysis.outputs if o.is_active), None)
    return {
        "status": "success",
        "data": {
            "analysis": {
                **analysis.to_dict(include_relations=True),
                "active_output": active_output.to_dict(include_rows=True) if active_output else None,
            }
        },
    }


@router.delete("/analyses/{analysis_id}")
def delete_analysis(analysis_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
    if analysis.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized to delete this analysis"})

    docpaths = [doc.file_path for doc in analysis.documents]
    if docpaths:
        from app.services.rag_pipeline import cleanup_pipeline_documents
        try:
            cleanup_pipeline_documents(docpaths)
        except Exception as exc:
            logger.warning("Could not clean up pipeline documents for analysis %s: %s", analysis_id, exc)

    from app.services.rag_pipeline import cleanup_web_chunks
    try:
        cleanup_web_chunks(analysis_id)
    except Exception as exc:
        logger.warning("Could not clean up web chunks for analysis %s: %s", analysis_id, exc)

    db.delete(analysis)
    db.commit()
    return {"status": "success", "message": "Analysis deleted"}


# ── Duplicate ─────────────────────────────────────────────────────────────────

@router.post("/analyses/{analysis_id}/duplicate")
def duplicate_analysis(analysis_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    source = db.get(Analysis, analysis_id)
    if not source:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
    if source.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized"})

    now = datetime.utcnow()
    copy = Analysis(
        user_id=user_id,
        name=f"{source.name} (Kopie)",
        # A copy has no pipeline thread behind it — never duplicate "running"
        status="draft" if source.status == "running" else source.status,
        notes=source.notes,
        created_at=now,
        updated_at=now,
    )
    db.add(copy)
    db.flush()

    if source.input:
        src_inp = source.input
        db.add(AnalysisInput(
            analysis_id=copy.id,
            model_id=src_inp.model_id,
            sector_id=src_inp.sector_id,
            prompt_template_id=src_inp.prompt_template_id,
            config_json=src_inp.config_json,
            notes=src_inp.notes,
        ))

    active_output = next((o for o in source.outputs if o.is_active), None)
    if active_output:
        new_output = AnalysisOutput(
            analysis_id=copy.id,
            generation_id=str(uuid.uuid4()),
            status=active_output.status,
            meta_json=active_output.meta_json,
            raw_payload_json=active_output.raw_payload_json,
            is_active=True,
            generated_at=now,
        )
        db.add(new_output)
        db.flush()

        rows = (
            db.query(AnalysisOutputRow)
            .filter_by(output_id=active_output.id)
            .order_by(AnalysisOutputRow.order_index)
            .all()
        )
        for row in rows:
            db.add(AnalysisOutputRow(
                output_id=new_output.id,
                handlungsfeld_id=row.handlungsfeld_id,
                handlungsfeld=row.handlungsfeld,
                kriterium_id=row.kriterium_id,
                kategorie_kriterium=row.kategorie_kriterium,
                ausschreibungskriterium=row.ausschreibungskriterium,
                ambitionsniveau_basis=row.ambitionsniveau_basis,
                ambitionsniveau_gute_praxis=row.ambitionsniveau_gute_praxis,
                ambitionsniveau_vorbild=row.ambitionsniveau_vorbild,
                quelle=row.quelle,
                chunk_ids=row.chunk_ids,
                status=row.status,
                order_index=row.order_index,
            ))

    db.commit()
    db.refresh(copy)

    active_out = next((o for o in copy.outputs if o.is_active), None)
    result = {
        **copy.to_dict(include_relations=False),
        "active_output_id": active_out.id if active_out else None,
        "active_output_generated_at": active_out.generated_at.isoformat() if active_out and active_out.generated_at else None,
        "outputs_count": len(copy.outputs),
    }
    return {"status": "success", "data": {"analysis": result}}


# ── Rerun ─────────────────────────────────────────────────────────────────────

@router.post("/analyses/{analysis_id}/rerun")
async def rerun_analysis(
    analysis_id: int,
    prompt_template_id: str = Form(...),
    name: str | None = Form(None),
    sector_id: str | None = Form(None),
    model_id: str | None = Form(None),
    config: str | None = Form(None),
    notes: str | None = Form(None),
    input_notes: str | None = Form(None),
    files: list[UploadFile] | None = File(default=None),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    from app.models.user_prompt_template import UserPromptTemplate
    from app.models.sector import Sector

    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
    if analysis.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized"})
    if analysis.status == "running":
        return JSONResponse(status_code=400, content={"status": "error", "message": "Analysis is already running"})

    user_template = db.query(UserPromptTemplate).filter_by(user_id=user_id, template_id=prompt_template_id).first()
    if not user_template:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Prompt template not found"})

    try:
        config_dict = json.loads(config) if config else None
    except json.JSONDecodeError:
        return JSONResponse(status_code=400, content={"status": "error", "message": "config must be valid JSON"})

    # Update analysis metadata
    if name is not None:
        analysis.name = name
    if notes is not None:
        analysis.notes = notes
    analysis.status = "running"
    analysis.completed_at = None
    analysis.updated_at = datetime.utcnow()

    # Update or create AnalysisInput
    analysis_input = analysis.input
    if not analysis_input:
        analysis_input = AnalysisInput(analysis_id=analysis.id)
        db.add(analysis_input)
    analysis_input.prompt_template_id = prompt_template_id
    analysis_input.sector_id = sector_id
    analysis_input.model_id = model_id
    analysis_input.config_json = config_dict
    if input_notes is not None:
        analysis_input.notes = input_notes

    # Deactivate old outputs
    for old_output in analysis.outputs:
        old_output.is_active = False

    now = datetime.utcnow()
    output = AnalysisOutput(analysis_id=analysis.id, status="pending", is_active=True, generated_at=now)
    db.add(output)
    db.flush()
    db.commit()

    # Upload new files if any
    doclist: list[str] = []
    files_list = files or []
    if files_list:
        from app.services.rag_pipeline import upload_document_to_pipeline
        for upload in files_list:
            file_bytes = await upload.read()
            pipeline_path = upload_document_to_pipeline(file_bytes, upload.filename)
            doclist.append(pipeline_path)
            db.add(AnalysisDocument(
                analysis_id=analysis.id,
                file_name=upload.filename,
                file_path=pipeline_path,
                mime_type=upload.content_type,
                size_bytes=len(file_bytes),
                source="user_upload",
            ))
        db.commit()

    from app.services import event_store
    event_store.create(analysis.id)

    raw_overrides = {
        k: v for k, v in ((config_dict or {}).get("overrides") or {}).items()
        if v is not None
    }
    skip_rag = bool(raw_overrides.pop("skip_rag", False))
    overrides = raw_overrides

    prompt_text = user_template.text
    if "{{SECTOR}}" in prompt_text and sector_id:
        sector = db.get(Sector, sector_id)
        sector_name = sector.name if sector else sector_id
        prompt_text = prompt_text.replace("{{SECTOR}}", sector_name)

    thread = threading.Thread(
        target=run_pipeline_background,
        args=(analysis.id, output.id, prompt_text, sector_id, overrides, doclist, skip_rag),
        daemon=True,
    )
    thread.start()

    return JSONResponse(status_code=200, content={
        "status": "success",
        "data": {
            "analysis": analysis.to_dict(include_relations=True),
            "output": output.to_dict(include_rows=True),
        },
    })


# ── Cancel ───────────────────────────────────────────────────────────────────

@router.post("/analyses/{analysis_id}/cancel")
def cancel_analysis(analysis_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> JSONResponse:
    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
    if analysis.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized"})
    if analysis.status != "running":
        return JSONResponse(status_code=400, content={"status": "error", "message": "Analysis is not running"})

    from app.services import event_store
    if not event_store.request_cancel(analysis_id):
        # No live pipeline thread (e.g. backend restarted mid-run) — the cancel
        # flag would never be seen, so finalize the analysis directly.
        analysis.status = "cancelled"
        analysis.completed_at = datetime.utcnow()
        for output in analysis.outputs:
            if output.is_active and output.status in ("pending", "running"):
                output.status = "cancelled"
        db.commit()
        return JSONResponse(status_code=200, content={"status": "success", "message": "Analysis cancelled"})
    return JSONResponse(status_code=202, content={"status": "success", "message": "Cancellation requested"})


# ── Evaluation ────────────────────────────────────────────────────────────────

def _compute_row_metrics(rows: list[AnalysisOutputRow]) -> dict:
    return {
        "chunkStats": compute_chunk_stats(rows),
        "lengthStats": compute_length_stats(rows),
        "ttrStats": compute_ttr_stats(rows),
        "jaccardStats": compute_jaccard_overlap(rows),
    }


@router.post("/analyses/{analysis_id}/evaluate")
def run_evaluation(analysis_id: int, body: EvaluationRunRequest, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
    if analysis.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized"})

    active_output = (
        db.query(AnalysisOutput)
        .filter_by(analysis_id=analysis.id, is_active=True)
        .order_by(AnalysisOutput.generated_at.desc())
        .first()
    )
    if not active_output:
        return JSONResponse(status_code=404, content={"status": "error", "message": "No active output found for this analysis"})

    rows = (
        db.query(AnalysisOutputRow)
        .filter_by(output_id=active_output.id)
        .filter(AnalysisOutputRow.status != "declined")
        .order_by(AnalysisOutputRow.order_index)
        .all()
    )

    try:
        result = run_evaluation_pipeline(analysis_id, body.model, rows)
    except TimeoutError:
        return JSONResponse(status_code=504, content={"status": "error", "message": "Evaluation request timed out"})
    except Exception as e:
        return JSONResponse(status_code=502, content={"status": "error", "message": str(e)})

    token_usage = (active_output.meta_json or {}).get("token_usage")
    evaluation_result = result.get("evaluation_result")
    if evaluation_result is not None:
        try:
            run = EvaluationRun(
                analysis_id=analysis_id,
                output_id=active_output.id,
                model=body.model,
                result_json={
                    "evaluation_result": evaluation_result,
                    "table_similarity": result.get("table_similarity"),
                },
            )
            db.add(run)
            db.commit()
            db.refresh(run)
            return {"status": "success", "data": {**result, "evaluation_run_id": run.id, "created_at": run.created_at.isoformat(), "tokenUsage": token_usage, **_compute_row_metrics(rows)}}
        except Exception as exc:
            logger.warning("Failed to persist evaluation run for analysis %s: %s", analysis_id, exc)

    return {"status": "success", "data": {**result, "tokenUsage": token_usage}}


@router.get("/analyses/{analysis_id}/evaluations")
def get_evaluations(
    analysis_id: int,
    latest: bool = Query(False),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> dict:
    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
    if analysis.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized"})

    query = (
        db.query(EvaluationRun)
        .filter_by(analysis_id=analysis_id)
        .order_by(EvaluationRun.created_at.desc())
    )
    if latest:
        run = query.first()
        if run is None:
            return {"status": "success", "data": {"evaluation": None}}
        rows = (
            db.query(AnalysisOutputRow)
            .filter_by(output_id=run.output_id)
            .filter(AnalysisOutputRow.status != "declined")
            .all()
        )
        output = db.get(AnalysisOutput, run.output_id)
        token_usage = (output.meta_json or {}).get("token_usage") if output else None
        result_dict = {**run.to_dict(), **_compute_row_metrics(rows), "tokenUsage": token_usage}
        return {"status": "success", "data": {"evaluation": result_dict}}

    runs = query.all()
    return {"status": "success", "data": {"evaluations": [r.to_dict() for r in runs]}}


# ── Phoenix spans ─────────────────────────────────────────────────────────────

@router.get("/analyses/{analysis_id}/spans")
def get_analysis_spans(analysis_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
    if analysis.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized"})

    try:
        from app.services.phoenix_client import get_project_id, get_spans_for_analysis
        project_id = get_project_id("rag-pipeline")
        if not project_id:
            return {"status": "success", "data": {"spans": [], "analysis_status": analysis.status}}

        spans = get_spans_for_analysis(
            project_id=project_id,
            started_at=analysis.started_at,
            ended_at=analysis.completed_at,
        )
        return {"status": "success", "data": {"spans": spans, "analysis_status": analysis.status}}
    except Exception as e:
        logger.warning(f"Phoenix query failed for analysis {analysis_id}: {e}")
        return {"status": "success", "data": {"spans": [], "analysis_status": analysis.status}}


# ── SSE stream ────────────────────────────────────────────────────────────────

@router.get("/analyses/{analysis_id}/stream")
def stream_analysis(
    analysis_id: int,
    token: str = Query(...),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    from app.dependencies import decode_token
    from fastapi import HTTPException as _HTTPException

    payload = decode_token(token)
    if payload.get("type") != "access":
        raise _HTTPException(status_code=401, detail="Access token required")
    user_id = int(payload["sub"])

    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        raise _HTTPException(status_code=404, detail="Analysis not found")
    if analysis.user_id != user_id:
        raise _HTTPException(status_code=403, detail="Not authorized")

    from app.services.event_store import get_generator

    return StreamingResponse(
        get_generator(analysis_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
