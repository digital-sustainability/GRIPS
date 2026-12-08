from __future__ import annotations

import logging
import re
from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user_id, require_admin
from app.models.prompt_template import PromptTemplate
from app.models.user_prompt_template import UserPromptTemplate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["prompt-templates"])


class PromptTemplateCreateRequest(BaseModel):
    name: str
    text: str


class PromptTemplateUpdateRequest(BaseModel):
    text: str


@router.get("/prompt-templates")
def get_prompt_templates(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    default_templates = db.query(PromptTemplate).all()
    user_templates = db.query(UserPromptTemplate).filter_by(user_id=user_id).all()
    user_template_ids = {t.template_id for t in user_templates}

    new_templates = []
    for dt in default_templates:
        if dt.id not in user_template_ids:
            new_templates.append(UserPromptTemplate.create_from_default(user_id, dt))

    if new_templates:
        try:
            for t in new_templates:
                db.add(t)
            db.commit()
            user_templates = db.query(UserPromptTemplate).filter_by(user_id=user_id).all()
        except Exception as e:
            db.rollback()
            return JSONResponse(status_code=500, content={"status": "error", "message": f"Failed to sync templates: {e}"})

    def _to_dict_with_default(t):
        result = t.to_dict()
        result["is_default"] = db.get(PromptTemplate, t.template_id) is not None
        return result

    return {"status": "success", "data": {"templates": [_to_dict_with_default(t) for t in user_templates]}}


@router.get("/prompt-templates/global")
def get_global_prompt_templates(_admin=Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    templates = db.query(PromptTemplate).all()
    return {"status": "success", "data": {"templates": [t.to_dict() for t in templates]}}


@router.post("/prompt-templates")
def create_prompt_template(body: PromptTemplateCreateRequest, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> JSONResponse:
    template_id = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")
    template_id = f"{template_id}-{int(datetime.utcnow().timestamp())}"

    new_template = UserPromptTemplate(user_id=user_id, template_id=template_id, name=body.name, text=body.text)
    db.add(new_template)
    try:
        db.commit()
        db.refresh(new_template)
        return JSONResponse(status_code=201, content={"status": "success", "data": {"template": new_template.to_dict()}, "message": "Template created successfully"})
    except Exception as e:
        db.rollback()
        return JSONResponse(status_code=500, content={"status": "error", "message": f"Failed to create template: {e}"})


@router.post("/prompt-templates/admin")
def create_prompt_template_for_all(body: PromptTemplateCreateRequest, _admin=Depends(require_admin), db: Session = Depends(get_db)) -> JSONResponse:
    template_id = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")
    template_id = f"{template_id}-{int(datetime.utcnow().timestamp())}"

    default_template = PromptTemplate(id=template_id, name=body.name, text=body.text)
    db.add(default_template)
    try:
        db.commit()
        db.refresh(default_template)
        return JSONResponse(status_code=201, content={"status": "success", "data": {"template": default_template.to_dict()}, "message": "Template created for all users successfully"})
    except Exception as e:
        db.rollback()
        return JSONResponse(status_code=500, content={"status": "error", "message": f"Failed to create template: {e}"})


@router.put("/prompt-templates/{template_id}")
def update_prompt_template(template_id: str, body: PromptTemplateUpdateRequest, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    user_template = db.query(UserPromptTemplate).filter_by(user_id=user_id, template_id=template_id).first()
    if not user_template:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Template not found for this user"})

    user_template.text = body.text
    try:
        db.commit()
        return {"status": "success", "data": {"template": user_template.to_dict()}, "message": "Template updated successfully"}
    except Exception as e:
        db.rollback()
        return JSONResponse(status_code=500, content={"status": "error", "message": f"Failed to update template: {e}"})


@router.delete("/prompt-templates/admin/{template_id}")
def delete_prompt_template_for_all(template_id: str, _admin=Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    default_template = db.get(PromptTemplate, template_id)
    if not default_template:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Default template not found"})

    try:
        db.query(UserPromptTemplate).filter_by(template_id=template_id).delete()
        db.delete(default_template)
        db.commit()
        return {"status": "success", "message": "Template deleted for all users successfully"}
    except Exception as e:
        db.rollback()
        return JSONResponse(status_code=500, content={"status": "error", "message": f"Failed to delete template: {e}"})


@router.delete("/prompt-templates/{template_id}")
def delete_prompt_template(template_id: str, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    user_template = db.query(UserPromptTemplate).filter_by(user_id=user_id, template_id=template_id).first()
    if not user_template:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Template not found for this user"})

    try:
        db.delete(user_template)
        db.commit()
        return {"status": "success", "message": "Template deleted successfully"}
    except Exception as e:
        db.rollback()
        return JSONResponse(status_code=500, content={"status": "error", "message": f"Failed to delete template: {e}"})
