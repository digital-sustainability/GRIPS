from __future__ import annotations

import logging
from typing import Literal
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db
from app.dependencies import get_current_user_id
from app.models.analysis import Analysis, AnalysisOutput, AnalysisOutputRow

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["rows"])


class AnalysisOutputRowUpdateRequest(BaseModel):
    status: Literal["pending", "accepted", "declined"] | None = None
    handlungsfeldId: str | None = None
    handlungsfeld: str | None = None
    kriteriumId: str | None = None
    kategorieKriterium: str | None = None
    ausschreibungskriterium: str | None = None
    ambitionsniveauBasis: str | None = None
    ambitionsniveauGutePraxis: str | None = None
    ambitionsniveauVorbild: str | None = None
    quelle: str | None = None


@router.patch("/analysis-output-rows/{row_id}")
def update_analysis_output_row(row_id: int, body: AnalysisOutputRowUpdateRequest, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    payload = body.model_dump(exclude_none=True)
    row = db.get(AnalysisOutputRow, row_id)
    if not row:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Row not found"})

    analysis = row.output.analysis
    if analysis.user_id != user_id:
        return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized for this row"})

    status = payload.get("status")
    if status:
        if status not in ["pending", "accepted", "declined"]:
            return JSONResponse(status_code=400, content={"status": "error", "message": "Invalid status"})
        row.status = status

    field_map = {
        "handlungsfeldId": "handlungsfeld_id",
        "handlungsfeld": "handlungsfeld",
        "kriteriumId": "kriterium_id",
        "kategorieKriterium": "kategorie_kriterium",
        "ausschreibungskriterium": "ausschreibungskriterium",
        "ambitionsniveauBasis": "ambitionsniveau_basis",
        "ambitionsniveauGutePraxis": "ambitionsniveau_gute_praxis",
        "ambitionsniveauVorbild": "ambitionsniveau_vorbild",
        "quelle": "quelle",
    }
    for client_key, model_attr in field_map.items():
        if client_key in payload:
            setattr(row, model_attr, payload[client_key])

    if payload:
        row.edited_by = user_id

    db.commit()
    return {"status": "success", "data": {"row": row.to_dict()}}


@router.get("/generated-criteria")
def get_generated_criteria(
    analysis_id: int | None = Query(None),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> dict:
    if analysis_id is not None and analysis_id <= 0:
        return JSONResponse(status_code=400, content={"status": "error", "message": "Invalid analysis_id"})

    if analysis_id is not None:
        analysis = db.get(Analysis, analysis_id)
        if not analysis:
            return JSONResponse(status_code=404, content={"status": "error", "message": "Analysis not found"})
        if analysis.user_id != user_id:
            return JSONResponse(status_code=403, content={"status": "error", "message": "Not authorized for this analysis"})
    else:
        analysis = db.query(Analysis).filter_by(user_id=user_id).order_by(Analysis.created_at.desc()).first()

    if not analysis:
        return {"status": "success", "data": {"criteria": []}}

    active_output = (
        db.query(AnalysisOutput)
        .filter_by(analysis_id=analysis.id, is_active=True)
        .order_by(AnalysisOutput.generated_at.desc())
        .first()
    )
    if not active_output:
        return {"status": "success", "data": {"criteria": []}}

    rows = (
        db.query(AnalysisOutputRow)
        .filter_by(output_id=active_output.id)
        .filter(AnalysisOutputRow.status != "declined")
        .order_by(AnalysisOutputRow.order_index)
        .all()
    )
    return {"status": "success", "data": {"criteria": [r.to_dict() for r in rows]}}
