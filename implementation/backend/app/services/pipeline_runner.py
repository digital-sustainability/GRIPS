from __future__ import annotations

import logging
from datetime import datetime

from app.database import SessionLocal
from app.models.analysis import Analysis, AnalysisOutput, AnalysisOutputRow

logger = logging.getLogger(__name__)

_SCALAR_FIELDS = [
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


def _normalize_row(raw: dict) -> dict:
    """Coerce list-typed scalar fields to their first element and validate types."""
    row = dict(raw)
    for field in _SCALAR_FIELDS:
        val = row.get(field)
        if isinstance(val, list):
            if not val:
                raise ValueError(f"Field '{field}' is an empty list")
            row[field] = val[0]
        if row.get(field) is not None and not isinstance(row[field], str):
            row[field] = str(row[field])
    return row


def _persist_rows(db, output_id: int, analysis_id: int, structured: list) -> None:
    """Write normalized criteria rows to the active output."""
    for idx, raw_row in enumerate(structured):
        try:
            row = _normalize_row(raw_row)
        except (ValueError, TypeError) as exc:
            logger.warning("Skipping row %d for analysis %d — normalization failed: %s", idx, analysis_id, exc)
            continue
        db.add(AnalysisOutputRow(
            output_id=output_id,
            handlungsfeld_id=row.get("handlungsfeldId"),
            handlungsfeld=row.get("handlungsfeld"),
            kriterium_id=row.get("kriteriumId"),
            kategorie_kriterium=row.get("kategorieKriterium"),
            ausschreibungskriterium=row.get("ausschreibungskriterium"),
            ambitionsniveau_basis=row.get("ambitionsniveauBasis"),
            ambitionsniveau_gute_praxis=row.get("ambitionsniveauGutePraxis"),
            ambitionsniveau_vorbild=row.get("ambitionsniveauVorbild"),
            quelle=row.get("quelle"),
            chunk_ids=row.get("chunk_ids"),
            status="pending",
            order_index=idx,
        ))


def _persist_meta(output: AnalysisOutput, token_usage: dict | None, run_id: str | None) -> None:
    """Merge token usage and run_id into AnalysisOutput.meta_json."""
    meta = dict(output.meta_json or {})
    if token_usage:
        meta["token_usage"] = token_usage
    if run_id:
        meta["run_id"] = run_id
    if meta:
        output.meta_json = meta


def run_pipeline_sync(
    db,
    analysis_id: int,
    output_id: int,
    prompt_text: str,
    sector_id: str | None,
    overrides: dict | None = None,
    doclist: list[str] | None = None,
    skip_rag: bool = False,
) -> tuple[list, dict | None, str | None]:
    """Synchronous core: stream the RAG pipeline and persist rows + meta.

    Caller owns the DB session and exception handling. Returns
    (structured_result, token_usage, run_id). Used by both the background-thread
    wrapper for the live UI flow and the synchronous experiment endpoint.
    """
    from app.services.rag_pipeline import call_pipeline_stream

    analysis = db.get(Analysis, analysis_id)
    output = db.get(AnalysisOutput, output_id)

    analysis.started_at = datetime.utcnow()
    db.commit()

    structured, token_usage, run_id = call_pipeline_stream(
        analysis_id=analysis_id,
        prompt=prompt_text,
        sector=sector_id,
        doclist=doclist or [],
        overrides=overrides or {},
        skip_rag=skip_rag,
    )

    _persist_rows(db, output.id, analysis_id, structured)

    analysis.status = "completed"
    analysis.completed_at = datetime.utcnow()
    output.status = "completed"
    _persist_meta(output, token_usage, run_id)
    db.commit()

    return structured, token_usage, run_id


def run_pipeline_background(
    analysis_id: int,
    output_id: int,
    prompt_text: str,
    sector_id: str | None,
    overrides: dict | None = None,
    doclist: list[str] | None = None,
    skip_rag: bool = False,
) -> None:
    """Background thread: call the RAG pipeline (streaming) and persist results."""
    from app.services import event_store
    from app.services.rag_pipeline import AnalysisCancelledError

    db = SessionLocal()
    try:
        run_pipeline_sync(
            db=db,
            analysis_id=analysis_id,
            output_id=output_id,
            prompt_text=prompt_text,
            sector_id=sector_id,
            overrides=overrides,
            doclist=doclist,
            skip_rag=skip_rag,
        )
    except AnalysisCancelledError:
        db.rollback()
        try:
            analysis = db.get(Analysis, analysis_id)
            output = db.get(AnalysisOutput, output_id)
            if analysis:
                analysis.status = "cancelled"
            if output:
                output.status = "cancelled"
            db.commit()
        except Exception:
            pass
        if doclist:
            from app.services.rag_pipeline import cleanup_pipeline_documents
            try:
                cleanup_pipeline_documents(doclist)
            except Exception as exc:
                logger.warning("Cleanup after cancel failed for analysis %s: %s", analysis_id, exc)
        from app.services.rag_pipeline import cleanup_web_chunks
        try:
            cleanup_web_chunks(analysis_id)
        except Exception as exc:
            logger.warning("Web chunk cleanup after cancel failed for analysis %s: %s", analysis_id, exc)
        event_store.put(analysis_id, {"type": "cancelled", "message": "Analysis cancelled by user"})
        logger.info("Analysis %s cancelled by user", analysis_id)
    except Exception as e:
        db.rollback()
        try:
            analysis = db.get(Analysis, analysis_id)
            output = db.get(AnalysisOutput, output_id)
            if analysis:
                analysis.status = "failed"
            if output:
                output.status = "failed"
            db.commit()
        except Exception:
            pass
        event_store.put(analysis_id, {"type": "error", "message": str(e)})
        logger.error("Pipeline failed for analysis %s: %s", analysis_id, e)
    finally:
        event_store.close(analysis_id)
        db.close()
