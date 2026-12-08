"""
Pipeline execution routes.

POST /run-pipeline         → run the full pipeline, returns PipelineOutput
POST /run-pipeline-stream  → run the pipeline and stream progress as SSE
POST /run-evaluation       → run LLM-as-a-judge evaluation
POST /upload-document      → save an uploaded PDF, return its absolute path
POST /cleanup-documents    → delete uploaded PDFs and their OpenSearch entries
GET  /download/{filename}  → download a generated Excel file
"""

import uuid
from pathlib import Path

from fastapi import APIRouter, Form, UploadFile, File
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from shared.phoenix_setup import get_tracer
from shared.schemas import PipelineRequest, PipelineOutput, EvaluationRequest, CleanupRequest, CleanupWebRequest, SectorUploadResponse
from coordinator.pipeline import run_pipeline
from coordinator.pipeline_stream import run_pipeline_stream
from coordinator.pipeline_stream_experimental import run_pipeline_stream_experimental
from coordinator.generation.generator_base import GeneratorStrategy, EXPERIMENTAL_FAMILY
from config import OUTPUT_PATH
from openinference.semconv.trace import SpanAttributes

router = APIRouter(tags=["pipeline"])

_tracer = get_tracer("http")


@router.post("/run-pipeline", response_model=PipelineOutput)
async def pipeline_endpoint(request: PipelineRequest) -> PipelineOutput:
    """
    Run the full RAG → verification → Excel pipeline.

    Body:
        prompt:  User query / compliance question
        doclist: List of absolute paths to user-uploaded PDFs (optional)
    """
    with _tracer.start_as_current_span("http.run_pipeline") as span:
        span.set_attribute(SpanAttributes.OPENINFERENCE_SPAN_KIND, "CHAIN")
        span.set_attribute("http.method", "POST")
        span.set_attribute("http.route", "/run-pipeline")
        span.set_attribute("pipeline.prompt_length", len(request.prompt))
        span.set_attribute("pipeline.doc_count", len(request.doclist))
        result = await run_pipeline(request)
        span.set_attribute(
            SpanAttributes.OUTPUT_VALUE,
            f"verified={result.verified_count}/{result.total_pairs}",
        )
        return result


@router.post("/run-pipeline-stream")
async def pipeline_stream_endpoint(request: PipelineRequest):
    """
    Run the full RAG pipeline and stream progress as Server-Sent Events.

    Each event is a JSON-encoded dict with at minimum:
        {"type": "step_start"|"step_complete"|"complete"|"error", "message": "..."}
    The final "complete" event contains {"data": {"structured_result": [...]}}.
    """
    with _tracer.start_as_current_span("http.run_pipeline_stream") as span:
        span.set_attribute(SpanAttributes.OPENINFERENCE_SPAN_KIND, "CHAIN")
        span.set_attribute("http.method", "POST")
        span.set_attribute("http.route", "/run-pipeline-stream")
        span.set_attribute("pipeline.prompt_length", len(request.prompt))
        span.set_attribute("pipeline.doc_count", len(request.doclist))

        parent_span = span

        raw_strategy = (request.overrides or {}).get("generator_strategy", GeneratorStrategy.STANDARD.value)
        try:
            strategy = GeneratorStrategy(raw_strategy)
        except ValueError:
            strategy = GeneratorStrategy.STANDARD
        stream_fn = run_pipeline_stream_experimental if strategy in EXPERIMENTAL_FAMILY else run_pipeline_stream

        return StreamingResponse(
            stream_fn(request, parent_span=parent_span),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )



@router.post("/run-evaluation")
async def run_llm_as_a_judge_evaluation(evaluation_request: EvaluationRequest):
    from coordinator.evaluation import run_evaluation
    result = await run_evaluation(evaluation_request)
    from fastapi.responses import JSONResponse
    return JSONResponse(content={
        "evaluation_result": result["rows"],
        "table_similarity": result["table_similarity"],
    })


@router.post("/upload-document")
async def upload_document(file: UploadFile = File(...)):
    """Save an uploaded PDF to the user_uploads directory and return its absolute path."""
    from config import USER_UPLOADS_PATH
    USER_UPLOADS_PATH.mkdir(parents=True, exist_ok=True)
    safe_filename = f"{uuid.uuid4().hex}_{Path(file.filename or 'upload.pdf').name}"
    dest = USER_UPLOADS_PATH / safe_filename
    contents = await file.read()
    dest.write_bytes(contents)
    return {"path": str(dest)}


@router.post("/upload-sector-document")
async def upload_sector_document(
    sector_id: str = Form(""),
    file: UploadFile = File(...),
    ingest: bool = Form(True),
):
    """Save a PDF into a sector-specific folder and optionally ingest it immediately.

    - Saves to ``data/sector_documents/{sector_id}/{uuid}_{filename}``
    - If ``ingest=True`` (default), parses, chunks, embeds and indexes into OpenSearch
    """
    from fastapi import HTTPException
    from config import SECTOR_DOCS_PATH

    import re
    if not sector_id:
        raise HTTPException(status_code=400, detail="sector_id is required")
    if not re.fullmatch(r"[a-zA-Z0-9_\-]+", sector_id):
        raise HTTPException(status_code=400, detail="sector_id contains invalid characters")

    sector_dir = SECTOR_DOCS_PATH / sector_id
    sector_dir.mkdir(parents=True, exist_ok=True)

    safe_filename = f"{uuid.uuid4().hex}_{Path(file.filename or 'upload.pdf').name}"
    dest = sector_dir / safe_filename
    contents = await file.read()
    dest.write_bytes(contents)

    chunks_indexed = 0
    if ingest:
        from mcp_servers.pdf_rag.indexer import index_pdf
        chunks_indexed = await index_pdf(str(dest), sector_id=sector_id)

    return SectorUploadResponse(path=str(dest), chunks_indexed=chunks_indexed)


@router.post("/cleanup-documents")
async def cleanup_documents(request: CleanupRequest):
    """Delete uploaded PDFs from disk and remove their chunks from OpenSearch."""
    import os
    from config import OPENSEARCH_PDF_INDEX, USER_UPLOADS_PATH, SECTOR_DOCS_PATH
    from shared.path_utils import to_relative
    from shared.opensearch_utils import get_client
    from shared.logging_config import get_logger

    logger = get_logger("cleanup")
    client = get_client()

    allowed_roots = (USER_UPLOADS_PATH.resolve(), SECTOR_DOCS_PATH.resolve())
    cleaned = 0
    skipped: list[str] = []

    for docpath in request.docpaths:
        resolved = Path(docpath).resolve()
        if not any(resolved.is_relative_to(root) for root in allowed_roots):
            logger.warning("Refusing to clean path outside upload directories: '%s'", docpath)
            skipped.append(docpath)
            continue
        rel = to_relative(resolved)
        try:
            client.delete_by_query(
                index=OPENSEARCH_PDF_INDEX,
                body={"query": {"term": {"docpath": rel}}},
            )
            logger.info("Deleted OpenSearch docs for '%s'", rel)
        except Exception as exc:
            logger.warning("Could not delete OpenSearch docs for '%s': %s", rel, exc)
        try:
            if os.path.exists(resolved):
                os.remove(resolved)
                logger.info("Deleted file '%s'", resolved)
        except Exception as exc:
            logger.warning("Could not delete file '%s': %s", resolved, exc)
        cleaned += 1

    return {"status": "ok", "cleaned": cleaned, "skipped": skipped}


@router.post("/cleanup-web-chunks")
async def cleanup_web_chunks(request: CleanupWebRequest):
    """Delete all web search chunks for a given analysis_id from the web_rag index."""
    from mcp_servers.web_rag.indexer import delete_web_chunks
    deleted = delete_web_chunks(request.analysis_id)
    return {"status": "ok", "deleted": deleted, "analysis_id": request.analysis_id}


@router.get("/download/{filename}")
async def download_excel(filename: str) -> FileResponse:
    """Download a previously generated Excel file by filename."""
    from fastapi import HTTPException
    filepath = (OUTPUT_PATH / filename).resolve()
    try:
        filepath.relative_to(OUTPUT_PATH.resolve())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        path=str(filepath),
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
