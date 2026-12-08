from __future__ import annotations

import json
import logging

import requests
from app.config import settings

logger = logging.getLogger(__name__)

_TIMEOUT = 3600  # 60 minutes

class AnalysisCancelledError(Exception):
    """Raised when the background thread detects a cancellation request."""


# Progress ranges per step, weighted by typical LLM/IO duration.
# step_start → range start, step_complete → range end,
# progress events → interpolated within the inner portion of the range.
_STEP_RANGES: dict[str, tuple[int, int]] = {
    "Parallel RAG Retrieval": (2,  18),
    "retrieval":               (2,  18),
    "gap_analysis":            (18, 23),
    "web_search":              (23, 25),
    "extraction":              (25, 66),
    "verification":            (66, 87),
    "generation":              (87, 99),
}


def _inject_progress(evt: dict, progress_counters: dict[str, int]) -> None:
    """Mutate evt to add a 'progress' int field (0–100) based on type and step."""
    evt_type = evt.get("type")
    step = evt.get("step")

    if evt_type == "complete":
        evt["progress"] = 100
        return

    if step not in _STEP_RANGES:
        return

    lo, hi = _STEP_RANGES[step]

    if evt_type == "step_start":
        evt["progress"] = lo
    elif evt_type == "step_complete":
        evt["progress"] = hi
    elif evt_type == "progress":
        # Distribute multiple progress events asymptotically within the inner
        # 80% of the step range so they stay between step_start and step_complete.
        count = progress_counters.get(step, 0) + 1
        progress_counters[step] = count
        inner_lo = lo + (hi - lo) * 0.05
        inner_hi = hi - (hi - lo) * 0.15
        fraction = 1.0 - (0.65 ** count)   # 0.35, 0.58, 0.72, 0.82, …
        evt["progress"] = int(inner_lo + fraction * (inner_hi - inner_lo))


def call_pipeline(prompt: str, sector: str | None, doclist: list | None = None) -> list:
    """
    POST to the RAG pipeline /run-pipeline and return structured_result.
    Blocks until the pipeline completes (called from a background thread).
    """
    payload = {
        "prompt": prompt,
        "doclist": doclist or [],
        "skip_rag": False,
        "sector": sector,
    }
    response = requests.post(
        f"{settings.RAG_PIPELINE_URL}/run-pipeline",
        json=payload,
        timeout=_TIMEOUT,
    )
    response.raise_for_status()
    data = response.json()
    structured = data.get("structured_result")
    if structured is None:
        raise ValueError("RAG pipeline response missing structured_result")
    return structured


def call_pipeline_stream(
    analysis_id: int,
    prompt: str,
    sector: str | None,
    doclist: list | None = None,
    overrides: dict | None = None,
    skip_rag: bool = False,
) -> tuple[list, dict | None, str | None]:
    """
    POST to /run-pipeline-stream, relay SSE events to the event store,
    and return (structured_result, token_usage, run_id) from the SSE stream.

    `run_id` is captured from the `run_started` event the pipeline emits at the
    start of each run; it is the basename of the per-run artifact directory in
    `rag_pipeline/data/outputs/`.

    Called from the background thread; blocks until the pipeline finishes.
    """
    from app.services import event_store

    payload = {
        "prompt": prompt,
        "doclist": doclist or [],
        "sector": sector,
        "analysis_id": analysis_id,
        "overrides": overrides or {},
        "skip_rag": skip_rag,
    }

    structured_result = None
    token_usage = None
    run_id: str | None = None
    progress_counters: dict[str, int] = {}

    endpoint = "run-pipeline-stream"
    with requests.post(
        f"{settings.RAG_PIPELINE_URL}/{endpoint}",
        json=payload,
        stream=True,
        timeout=_TIMEOUT,
    ) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line:
                continue
            if isinstance(line, bytes):
                line = line.decode("utf-8")
            if not line.startswith("data: "):
                continue
            try:
                evt = json.loads(line[6:])
            except Exception:
                continue

            _inject_progress(evt, progress_counters)
            event_store.put(analysis_id, evt)

            if event_store.is_cancelled(analysis_id):
                raise AnalysisCancelledError("Cancelled by user")

            evt_type = evt.get("type")
            if evt_type == "complete":
                structured_result = (evt.get("data") or {}).get("structured_result")
            elif evt_type == "token_usage":
                token_usage = evt.get("data")
            elif evt_type == "run_started":
                run_id = (evt.get("data") or {}).get("run_id")
            elif evt_type == "error":
                raise ValueError(f"Pipeline error: {evt.get('message')}")

    if structured_result is None:
        raise ValueError("Pipeline stream ended without returning structured_result")
    return structured_result, token_usage, run_id


def upload_document_to_pipeline(file_bytes: bytes, filename: str) -> str:
    """Upload a PDF to the RAG pipeline's user_uploads directory.

    Returns the absolute path of the saved file on the RAG pipeline container.
    """
    response = requests.post(
        f"{settings.RAG_PIPELINE_URL}/upload-document",
        files={"file": (filename, file_bytes, "application/pdf")},
        timeout=120,
    )
    response.raise_for_status()
    return response.json()["path"]


def upload_sector_document_to_pipeline(
    file_bytes: bytes, filename: str, sector_id: str, *, ingest: bool = True
) -> tuple[str, int]:
    """Upload a PDF to a sector-specific folder and optionally ingest it.

    Returns (absolute_path, chunks_indexed).
    """
    response = requests.post(
        f"{settings.RAG_PIPELINE_URL}/upload-sector-document",
        files={"file": (filename, file_bytes, "application/pdf")},
        data={"sector_id": sector_id, "ingest": str(ingest).lower()},
        timeout=900,
    )
    response.raise_for_status()
    data = response.json()
    return data["path"], data["chunks_indexed"]


def cleanup_pipeline_documents(docpaths: list[str]) -> None:
    """Ask the RAG pipeline to delete uploaded files and their OpenSearch entries.

    Raises on connection failure or non-2xx response so callers can abort the
    DB deletion rather than silently orphaning chunks in OpenSearch.
    """
    if not docpaths:
        return
    response = requests.post(
        f"{settings.RAG_PIPELINE_URL}/cleanup-documents",
        json={"docpaths": docpaths},
        timeout=60,
    )
    response.raise_for_status()


def cleanup_web_chunks(analysis_id: int) -> None:
    """Ask the RAG pipeline to delete all web search chunks for this analysis."""
    try:
        requests.post(
            f"{settings.RAG_PIPELINE_URL}/cleanup-web-chunks",
            json={"analysis_id": analysis_id},
            timeout=60,
        )
    except Exception as exc:
        logger.warning("Web chunk cleanup request to RAG pipeline failed for analysis %s: %s", analysis_id, exc)


# ── OpenRouter model list (process-lifetime cache) ────────────────────────────

_openrouter_models_cache: list | None = None


def get_openrouter_models() -> list:
    """Fetch available OpenRouter models from the RAG pipeline, cached for the process lifetime."""
    global _openrouter_models_cache
    if _openrouter_models_cache is not None:
        return _openrouter_models_cache
    response = requests.get(f"{settings.RAG_PIPELINE_URL}/openrouter-models", timeout=15)
    response.raise_for_status()
    _openrouter_models_cache = response.json().get("models", [])
    return _openrouter_models_cache
