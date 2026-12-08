"""
RAG Verification Pipeline — FastAPI entry point.

POST /run-pipeline         →  run the full pipeline, returns PipelineOutput + excel path
POST /run-pipeline-stream  →  stream pipeline progress as SSE
POST /run-evaluation       →  LLM-as-a-judge evaluation
GET  /download/{fn}        →  download the generated Excel file
GET  /chunks/{id}          →  chunk metadata (bbox, page, source)
GET  /chunks/{id}/pdf      →  stream source PDF
GET  /chunks/{id}/image    →  serve table screenshot PNG
GET  /health               →  health check
GET  /config-schema        →  user-configurable pipeline parameters
GET  /openrouter-models    →  available OpenRouter models

Start with:
    uvicorn main:app --reload --port 8000
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from shared.phoenix_setup import init_phoenix
from shared.logging_config import get_logger

logger = get_logger("main")

# Initialize Phoenix tracing before any Anthropic clients are created
init_phoenix()

app = FastAPI(
    title="RAG Verification Pipeline",
    description="Agentic RAG + verification pipeline with MCP-based microservices",
    version="0.1.0",
)

# Routers
from dev_routes import router as dev_router  # noqa: E402
from routes.pipeline import router as pipeline_router  # noqa: E402
from routes.chunks import router as chunks_router  # noqa: E402

app.include_router(dev_router)
app.include_router(pipeline_router)
app.include_router(chunks_router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


@app.get("/config-schema")
async def config_schema() -> dict:
    """Return the registry of user-configurable pipeline parameters."""
    from shared.configurable_params import CONFIGURABLE_PARAMS
    return {"params": CONFIGURABLE_PARAMS}


@app.get("/openrouter-models")
async def openrouter_models() -> dict:
    """Fetch and return the list of available models from OpenRouter."""
    import httpx
    from config import OPENROUTER_API_KEY

    headers = {
        "HTTP-Referer": "http://localhost:3000",
        "X-Title": "RAG Verification Pipeline",
    }
    if OPENROUTER_API_KEY:
        headers["Authorization"] = f"Bearer {OPENROUTER_API_KEY}"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get("https://openrouter.ai/api/v1/models", headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(status_code=502, detail=f"Could not fetch OpenRouter models: {e}")

    models = [
        {"id": m["id"], "name": m.get("name", m["id"])}
        for m in data.get("data", [])
    ]
    return {"models": models}


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/clean-output")
async def clean_output(rows: list[dict]) -> list[dict]:
    """Strip internal Chunk references from all string fields in each row.

    Accepts the raw JSON array produced by the pipeline and returns the same
    structure with all ``(Chunk XYZ)`` references removed — suitable for
    download as JSON or CSV without internal identifiers leaking into the output.
    """
    from shared.nlp_utils import strip_chunk_refs
    return [strip_chunk_refs(row) for row in rows]
