"""
All Pydantic data contracts for the RAG pipeline.
Every MCP boundary uses these types - no raw dicts crossing service boundaries.
"""

from __future__ import annotations
from enum import Enum
from pathlib import Path
from typing import Any
import uuid
from pydantic import BaseModel, Field, field_validator


# ── Enums ─────────────────────────────────────────────────────────────────────


class SourceType(str, Enum):
    internal = "internal"  # Toolbox / EU-GPP pre-indexed docs
    pdf = "pdf"  # User-uploaded or internal PDFs
    web = "web"  # Live web sources


# ── Pipeline entry ────────────────────────────────────────────────────────────


class PipelineRequest(BaseModel):
    prompt: str
    doclist: list[str] = Field(default_factory=list)  # absolute file paths to PDFs
    skip_rag: bool = False  # skip RAG retrieval, use only web search
    sector: str | None = None  # filter internal RAG to a specific sector folder
    analysis_id: int  # caller-provided ID tying web chunks + PDF docs to this analysis lifecycle
    # Per-request overrides for configurable pipeline parameters.
    # Keys match the "key" field in shared/configurable_params.py.
    # Any key absent or None falls back to the config.py default.
    overrides: dict[str, int | str] = Field(default_factory=dict)
    run_dir: Path | None = Field(default=None, exclude=True)  # set internally by pipeline, not from API


# ── Evaluation Request ────────────────────────────────────────────────────────────


class EvaluationRequest(BaseModel):
    analysis_id: str
    model: str | None = None
    rows: list[dict[str, Any]] = Field(default_factory=list)


class TableSimilarityResult(BaseModel):
    """Table-level diversity score (1-5; 5 = broad themes, 1 = strongly redundant)."""
    diversitaetsscore: int = Field(ge=1, le=5)
    begruendung: str


class EvaluationResponse(BaseModel):
    rows: list[dict[str, Any] | None]
    table_similarity: TableSimilarityResult | None = None


# ── Image table enrichment ────────────────────────────────────────────────────


class EnrichImageTablesRequest(BaseModel):
    indices: list[str] = Field(
        default_factory=lambda: ["pdf_rag"],
        description="OpenSearch indices to scan.",
    )
    docpath: str | None = Field(
        default=None,
        description="Narrow enrichment to a specific PDF path (pdf_rag index only).",
    )
    dry_run: bool = Field(
        default=False,
        description="Describe tables but do not write back to OpenSearch.",
    )


# ── RAG ───────────────────────────────────────────────────────────────────────


class RagChunk(BaseModel):
    chunk: str
    chunk_id: str | None = None  # SHA-256[:12] of chunk text — stable identity across runs
    score: float
    source_type: SourceType
    source_path: str | None = None  # file path or URL origin
    page_number: int | None = None
    section_heading: str | None = None
    chunk_position: int | None = None  # position within source document (e.g. chunk index or byte offset)
    element_type: str | None = None  # "text" | "table" | "list_item" | "footnote" | "caption" | "heading"
    is_image_table: bool = False  # True → metadata["image_path"] holds the PNG for multimodal retrieval
    is_neighbor: bool = False  # True → fetched as surrounding-context neighbor, not a direct hit
    neighbor_of: str | None = None  # chunk_id of the direct hit this neighbor was fetched for
    metadata: dict[str, Any] = Field(default_factory=dict)
    cleaned_text: str | None = None  # deep_clean(chunk) — used for embeddings and frontend display


class RagResult(BaseModel):
    chunks: list[RagChunk]


class MergedRagResult(BaseModel):
    chunks: list[RagChunk]
    avg_similarity: float


# ── Gap analysis ──────────────────────────────────────────────────────────────


class GapAnalysis(BaseModel):
    sufficient: bool
    avg_similarity: float
    reason: str


# ── Web search ────────────────────────────────────────────────────────────────


class WebSearchResult(BaseModel):
    title: str
    url: str
    content: str
    score: float
    chunk_id: str | None = None  # set after indexing into web_rag OpenSearch index


class WebSearchRawResponse(BaseModel):
    query: str
    results: list[WebSearchResult]


class WebSearchSynthesisResponse(BaseModel):
    answer: str
    sources: list[dict]  # [{"title": str, "url": str}]
    chunk_id: str | None = None  # set after indexing synthesis answer into web_rag


# ── Statement extraction ──────────────────────────────────────────────────────


class StatementPair(BaseModel):
    pair_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    statement: str
    source_type: SourceType
    chunk_id: str | None = None  # universal — stable chunk identity from OpenSearch (web_rag / pdf_rag)
    chunk_text: str | None = None  # pdf/internal: resolved from chunk_id after extraction
    source_path: str | None = None  # pdf/internal only: originating file path


# ── Verification ──────────────────────────────────────────────────────────────


class VerificationResult(BaseModel):
    pair_id: str
    statement: str
    url: str | None = None  # web: resolved from web_rag during verification (display only)
    source_path: str | None = None  # pdf/internal: originating file path
    chunk_id: str | None = None  # universal: stable chunk identity from OpenSearch
    statement_true: bool
    confidence: float | None = None  # present only when statement_true=True
    reason: str | None = None  # present only when statement_true=False


# ── Retry ─────────────────────────────────────────────────────────────────────


class FailedSource(BaseModel):
    url: str | None = None
    statement: str
    reason: str


# ── Final output ──────────────────────────────────────────────────────────────


class PipelineOutput(BaseModel):
    verified_pairs: list[VerificationResult]
    verified_count: int
    total_pairs: int
    structured_result: list[dict[str, Any]]


class RowVerificationResult(BaseModel):
    """Result of post-generation verification for a single Zuschlagskriterium row."""
    kriterium_id: str
    handlungsfeld_id: str
    grounded: bool
    confidence: float | None = None
    reason: str | None = None
    chunk_ids_checked: list[str] = Field(default_factory=list)
    chunk_ids_missing: list[str] = Field(default_factory=list)


class CleanupRequest(BaseModel):
    docpaths: list[str]


class CleanupWebRequest(BaseModel):
    analysis_id: int


class SectorUploadResponse(BaseModel):
    path: str
    chunks_indexed: int
