from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user_id, require_admin
from app.models.sector import Sector, SectorDocument

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["sectors"])


def _slugify(name: str) -> str:
    """Convert a display name to a URL/DB-safe slug ID."""
    slug = name.lower()
    # Replace umlauts and special chars
    slug = slug.replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue').replace('ß', 'ss')
    # Replace anything not alphanumeric with underscore
    slug = re.sub(r'[^a-z0-9]+', '_', slug)
    # Strip leading/trailing underscores
    slug = slug.strip('_')
    return slug


# ── Sector CRUD ───────────────────────────────────────────────────────────────

@router.get("/sectors")
def list_sectors(_uid: int = Depends(get_current_user_id), db: Session = Depends(get_db)) -> dict:
    sectors = db.query(Sector).order_by(Sector.name).all()
    return {
        "status": "success",
        "data": {
            "sectors": [s.to_dict(include_document_count=True) for s in sectors],
        },
    }


@router.post("/sectors")
def create_sector(
    body: dict,
    user=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    name = (body.get("name") or "").strip()
    if not name:
        return JSONResponse(status_code=400, content={"status": "error", "message": "name is required"})

    sector_id = _slugify(name)
    if not sector_id:
        return JSONResponse(status_code=400, content={"status": "error", "message": "Could not generate a valid ID from the given name"})

    # Ensure uniqueness — append a counter if slug already exists
    base_id = sector_id
    counter = 1
    while db.get(Sector, sector_id):
        sector_id = f"{base_id}_{counter}"
        counter += 1

    sector = Sector(id=sector_id, name=name)
    db.add(sector)
    db.commit()
    db.refresh(sector)
    return JSONResponse(status_code=201, content={"status": "success", "data": {"sector": sector.to_dict(include_document_count=True)}})


@router.patch("/sectors/{sector_id}")
def update_sector(
    sector_id: str,
    body: dict,
    user=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    sector = db.get(Sector, sector_id)
    if not sector:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Sector not found"})

    name = (body.get("name") or "").strip()
    if not name:
        return JSONResponse(status_code=400, content={"status": "error", "message": "name is required"})

    sector.name = name
    db.commit()
    db.refresh(sector)
    return {"status": "success", "data": {"sector": sector.to_dict(include_document_count=True)}}


@router.delete("/sectors/{sector_id}")
def delete_sector(
    sector_id: str,
    user=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    sector = db.get(Sector, sector_id)
    if not sector:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Sector not found"})

    # Clean up all documents: files on pipeline + OpenSearch chunks
    docpaths = [doc.file_path for doc in sector.documents]
    if docpaths:
        from app.services.rag_pipeline import cleanup_pipeline_documents
        try:
            cleanup_pipeline_documents(docpaths)
        except Exception as exc:
            logger.error("Could not clean up pipeline documents for sector %s: %s", sector_id, exc)
            return JSONResponse(
                status_code=502,
                content={"status": "error", "message": f"Failed to remove sector documents from vector store: {exc}"},
            )

    db.delete(sector)
    db.commit()
    return {"status": "success", "message": "Sector deleted"}


# ── Sector Document Management ────────────────────────────────────────────────

@router.get("/sectors/{sector_id}/documents")
def list_sector_documents(
    sector_id: str,
    user=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    sector = db.get(Sector, sector_id)
    if not sector:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Sector not found"})

    return {
        "status": "success",
        "data": {"documents": [doc.to_dict() for doc in sector.documents]},
    }


@router.post("/sectors/{sector_id}/documents")
async def upload_sector_documents(
    sector_id: str,
    files: list[UploadFile] = File(...),
    user=Depends(require_admin),
    db: Session = Depends(get_db),
) -> JSONResponse:
    sector = db.get(Sector, sector_id)
    if not sector:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Sector not found"})

    if not files:
        return JSONResponse(status_code=400, content={"status": "error", "message": "No files provided"})

    from app.services.rag_pipeline import upload_sector_document_to_pipeline

    uploaded = []
    for upload in files:
        if upload.content_type not in ("application/pdf", "application/octet-stream") and not upload.filename.lower().endswith(".pdf"):
            return JSONResponse(
                status_code=400,
                content={"status": "error", "message": f"Only PDF files are allowed (got {upload.filename})"},
            )

        file_bytes = await upload.read()

        try:
            pipeline_path, chunks_indexed = upload_sector_document_to_pipeline(
                file_bytes, upload.filename, sector_id
            )
            logger.info(
                "Uploaded + ingested sector document %s → %s (%d chunks)",
                upload.filename, pipeline_path, chunks_indexed,
            )
        except Exception as exc:
            logger.error("Failed to upload sector document %s to pipeline: %s", upload.filename, exc)
            return JSONResponse(
                status_code=502,
                content={"status": "error", "message": f"Failed to upload {upload.filename} to pipeline: {exc}"},
            )

        doc = SectorDocument(
            sector_id=sector_id,
            file_name=upload.filename,
            file_path=pipeline_path,
            mime_type=upload.content_type,
            size_bytes=len(file_bytes),
        )
        db.add(doc)
        uploaded.append(doc)

    db.commit()
    for doc in uploaded:
        db.refresh(doc)

    return JSONResponse(
        status_code=201,
        content={"status": "success", "data": {"documents": [doc.to_dict() for doc in uploaded]}},
    )


@router.delete("/sectors/{sector_id}/documents/{doc_id}")
def delete_sector_document(
    sector_id: str,
    doc_id: int,
    user=Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    doc = db.query(SectorDocument).filter_by(id=doc_id, sector_id=sector_id).first()
    if not doc:
        return JSONResponse(status_code=404, content={"status": "error", "message": "Document not found"})

    from app.services.rag_pipeline import cleanup_pipeline_documents
    try:
        cleanup_pipeline_documents([doc.file_path])
    except Exception as exc:
        logger.error("Could not clean up pipeline document %s: %s", doc.file_path, exc)
        return JSONResponse(
            status_code=502,
            content={"status": "error", "message": f"Failed to remove document from vector store: {exc}"},
        )

    db.delete(doc)
    db.commit()
    return {"status": "success", "message": "Document deleted"}
