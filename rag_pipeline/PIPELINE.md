# RAG Verification Pipeline — Comprehensive Technical Guide

## Table of Contents

1. [Introduction](#introduction)
2. [Architecture Overview](#architecture-overview)
3. [Data Models & Schemas](#data-models--schemas)
4. [Step 1: Parallel RAG Retrieval](#step-1-parallel-rag-retrieval)
5. [Step 2: Intelligence Gate](#step-2-intelligence-gate)
6. [Step 3: Web Search if Insufficient](#step-3-web-search-if-insufficient)
7. [Step 4: Extract Statement-Source Pairs](#step-4-extract-statement-source-pairs)
8. [Step 5: Verify with Retry Loop](#step-5-verify-with-retry-loop)
9. [Step 6: Persist Verified Statements](#step-6-persist-verified-statements)
10. [Step 7: Generate Structured Criteria (JSON)](#step-7-generate-structured-criteria-json)
11. [Experimental Pipeline (Generate-then-Verify)](#experimental-pipeline-generate-then-verify)
12. [Evaluation (LLM-as-a-Judge)](#evaluation-llm-as-a-judge)
13. [Cross-Cutting Concepts](#cross-cutting-concepts)
14. [Configuration Reference](#configuration-reference)
15. [Data Flow Diagram](#data-flow-diagram)

---

## Introduction

The **RAG Verification Pipeline** is a deterministic, multi-stage system for retrieving, extracting, and verifying factual statements from sector documents and user-uploaded PDFs (both stored in OpenSearch) and the web, and for turning them into structured Swiss sustainable public procurement criteria (Handlungsfelder + Zuschlagskriterien).

### Purpose

Given a user query (and optionally a sector and uploaded PDFs), the pipeline:
1. Retrieves relevant document chunks from the sector corpus, the cross-sector corpus, and uploaded PDFs
2. Decides if retrieved information is sufficient to answer the query
3. Optionally performs web searches to supplement local knowledge
4. Extracts discrete factual claims from all sources
5. Verifies each claim against its original source
6. Generates a JSON table of procurement criteria grounded in the verified statements

### Key Philosophy

This pipeline enforces **explicit orchestration**: the LLM is invoked only at named, tightly scoped decision points (gap analysis, query optimization, statement extraction, web synthesis on retries, per-claim verification, criteria generation), not arbitrarily throughout. This ensures:
- **Reproducibility**: Same inputs → same execution path
- **Observability**: Every LLM call is logged and traced (Phoenix / OpenTelemetry)
- **Cost Control**: LLM usage is predictable and bounded; token usage is recorded per run
- **Quality**: Verification is systematic, not subjective

### Quick Facts

| Aspect | Details |
|--------|---------|
| **Language** | German (domain-specific prompts) |
| **LLM access** | OpenRouter only (`shared/llm_client.py`, OpenAI SDK) |
| **Primary LLM** | `COORDINATOR_MODEL` — default `anthropic/claude-sonnet-4-5` (gap analysis, extraction, query optimization, synthesis, generation) |
| **Verification LLM** | `CHECKER_MODEL` — default `anthropic/claude-haiku-4-5` (per-claim verification, row verification) |
| **Vector store** | OpenSearch (`pdf_rag` hybrid BM25+kNN index, `web_rag` key-value index) |
| **Architecture** | Deterministic waterfall with intelligent gates |
| **Input** | `PipelineRequest`: prompt, `analysis_id`, optional sector, uploaded PDF paths, per-run overrides |
| **Output** | `PipelineOutput` with verified pairs and `structured_result` (JSON criteria rows) |
| **Verification Lanes** | 2 (Web sources and PDF sources follow different verification paths) |
| **Success Criteria** | Minimum of N verified statements (configurable, default: 1) |

---

## Architecture Overview

### High-Level Flow

```
User Query (+ sector, uploaded PDFs)
    ↓
[STEP 1] Parallel RAG Retrieval → Chunks from sector + cross-sector + uploaded PDFs (OpenSearch)
    ↓
[STEP 2] Intelligence Gate → Decision: sufficient information?
    ├─ YES → Skip web search
    ├─ NO  → [STEP 3] Web Search (Tavily, indexed into web_rag)
    ↓
[STEP 4] Extract Pairs → LLM extracts claims + chunk_ids; deterministic backfill
    ↓
[STEP 5] Verify Loop → Route through verification lanes (MCP checker)
    ├─ Web sources: Ping → Semantic → LLM
    ├─ PDF sources: Semantic → LLM
    ├─ Success? (verified ≥ MIN) → Done
    └─ Fail? (verified < MIN & retries < MAX) → Retry with optimized query + synthesis search
    ↓
[STEP 6] Persist Verified → verified.txt in run directory
    ↓
[STEP 7] Generate JSON → Strategy-selected generator → generated.json
    ↓
PipelineOutput (verified_pairs + structured_result)
```

The SSE endpoint (`POST /run-pipeline-stream`) routes all strategies other than `standard` to a separate **experimental** flow that skips Steps 4–6 and verifies generated rows afterwards (see [Experimental Pipeline](#experimental-pipeline-generate-then-verify)).

### Data Lanes

The pipeline routes sources through appropriate verification strategies:

#### 1. **Sector / PDF RAG Lane**
- Source: OpenSearch `pdf_rag` index — sector documents (`data/sector_documents/{sector_id}/`) and user-uploaded PDFs (`data/user_uploads/`), distinguished by the `docpath` field
- Retrieval: hybrid BM25 + kNN (RRF search pipeline) or pure cosine kNN, per `OPENSEARCH_SEARCH_MODE`
- Verification: PDF lane (semantic + LLM)
- Traceability: `chunk_id` + source file path

#### 2. **Web Lane**
- Source: Tavily API (raw results, or results synthesized by `COORDINATOR_MODEL` on retries); every result is indexed into OpenSearch `web_rag` with a deterministic `chunk_id`
- Verification: Web lane (ping + semantic + LLM)
- Traceability: `chunk_id` → URL (resolved from `web_rag`)

`SourceType` still has an `internal` member, but current retrieval only produces `pdf` and `web` chunks; `internal` pairs (if the LLM emits them) are routed to the PDF lane.

### Core Principles

1. **Deterministic Execution**: Control flow is explicit (if/else), not probabilistic
2. **Named LLM Decision Points**:
   - Gap analysis (borderline sufficiency)
   - Query optimization (initial web search + retry refinement)
   - Statement extraction (claim identification)
   - Web synthesis (verification retries)
   - Criteria generation (Step 7)
   - *(Plus verification, which happens per-claim, and row verification in the experimental flow)*
3. **MCP-Based Architecture**: Retrieval, web search, and verification are called over HTTP on a unified FastMCP server
4. **Asynchronous Where Possible**: Step 1 (RAG queries), Step 3 (web searches), Step 5 (verification runs concurrently on the MCP side)
5. **Conservative Defaults**: When unsure, choose "insufficient" or "unverified" (fail safe)
6. **Per-run Overrides**: `PipelineRequest.overrides` are resolved via `shared/run_config.py` ContextVars (`resolve(key, default)`), so concurrent runs don't interfere

---

## Data Models & Schemas

All data flowing through the pipeline is strongly typed using Pydantic models in `shared/schemas.py`. Key models:

### Entry Point

```python
class PipelineRequest(BaseModel):
    prompt: str                    # User query
    doclist: list[str] = []        # Absolute paths to user-uploaded PDFs (optional)
    skip_rag: bool = False         # Skip retrieval + gap analysis, use only web search
    sector: str | None = None      # Sector folder to query (sector_documents/{sector})
    analysis_id: int               # Ties web chunks + uploaded docs to this analysis
    overrides: dict[str, int | str] = {}  # Keys from shared/configurable_params.py
    run_dir: Path | None           # Set internally by the pipeline (excluded from API)
```

### RAG Retrieval Output

```python
class RagChunk(BaseModel):
    chunk: str                     # Text content
    chunk_id: str | None           # SHA-256[:12] — stable identity across runs
    score: float                   # Retrieval score (RRF/hybrid or cosine)
    source_type: SourceType        # Enum: "internal" | "pdf" | "web"
    source_path: str | None        # File path
    page_number: int | None
    section_heading: str | None
    chunk_position: int | None
    element_type: str | None       # "text" | "table" | "list_item" | ...
    is_image_table: bool = False
    is_neighbor: bool = False
    neighbor_of: str | None
    metadata: dict                 # e.g. {"cross_sector": True}
    cleaned_text: str | None

class MergedRagResult(BaseModel):
    chunks: list[RagChunk]         # Sorted by score (descending), optionally reranked
    avg_similarity: float          # Average score across all chunks
```

### Gap Analysis Decision

```python
class GapAnalysis(BaseModel):
    sufficient: bool               # Decision: is retrieved info enough?
    avg_similarity: float          # Average score of chunks
    reason: str                    # Explanation
```

### Web Search Results

```python
class WebSearchResult(BaseModel):
    title: str
    url: str
    content: str                   # Excerpt from Tavily
    score: float                   # Relevance score from Tavily
    chunk_id: str | None           # Set after indexing into web_rag

class WebSearchRawResponse(BaseModel):
    query: str
    results: list[WebSearchResult]

class WebSearchSynthesisResponse(BaseModel):
    answer: str                    # LLM-synthesized answer
    sources: list[dict]            # [{"title": str, "url": str}, ...]
    chunk_id: str | None           # Set after indexing the answer into web_rag
```

### Extracted Claims

```python
class StatementPair(BaseModel):
    pair_id: str                   # uuid4()[:8]
    statement: str                 # Extracted claim
    source_type: SourceType        # "web" | "pdf" | "internal"
    chunk_id: str | None           # Chunk identity (web_rag or pdf_rag)
    chunk_text: str | None         # Backfilled from chunk_id after extraction
    source_path: str | None        # pdf/internal only, backfilled
```

### Verification Result

```python
class VerificationResult(BaseModel):
    pair_id: str
    statement: str
    url: str | None                # web: resolved from web_rag during verification
    source_path: str | None        # pdf/internal
    chunk_id: str | None
    statement_true: bool           # True=verified, False=rejected
    confidence: float | None       # Present only when statement_true=True
    reason: str | None             # Present only when statement_true=False

class FailedSource(BaseModel):
    url: str | None
    statement: str
    reason: str
```

### Final Output

```python
class PipelineOutput(BaseModel):
    verified_pairs: list[VerificationResult]
    verified_count: int
    total_pairs: int
    structured_result: list[dict]  # Generated criteria rows (JSON)
```

Other models: `RowVerificationResult` (experimental row grounding), `EvaluationRequest` / `EvaluationResponse` / `TableSimilarityResult` (evaluation), `EnrichImageTablesRequest`, `CleanupRequest`, `CleanupWebRequest`, `SectorUploadResponse`.

---

## Step 1: Parallel RAG Retrieval

### What It Does

Simultaneously queries the sector corpus, the cross-sector corpus, and each user-uploaded PDF in OpenSearch. Results are deduplicated by `chunk_id`, sorted by score, optionally reranked, and merged into a single result set.

### How It Works

#### Entry Point
- Input: `PipelineRequest(prompt, doclist, sector, ...)`
- Output: `MergedRagResult(chunks, avg_similarity)`

#### Parallel Queries

The function `_retrieve_all()` spawns concurrent async tasks (all via MCP):

1. **Sector Query** (if `request.sector` is set): `query_sector_rag(query, topk, sector_id, search_mode)`
   - Matches all `pdf_rag` docs whose `docpath` starts with `data/sector_documents/{sector_id}/`
   - Returns up to `rag_top_k` chunks (`RAG_TOP_K = 25`)

2. **Cross-Sector Query** (if sector ≠ `CROSS_SECTOR_ID`): `query_sector_rag(..., sector_id="produktuebergreifende_kriterien")`
   - Returns up to `CROSS_SECTOR_TOP_K = 10` chunks, tagged `metadata["cross_sector"] = True`

3. **PDF Queries** (one per uploaded file): `query_pdf_rag(query, topk, docpath, search_mode)`
   - Filters `pdf_rag` by `docpath`; indexes the PDF on demand if it isn't indexed yet (or the index needs a rebuild)
   - Source type: `"pdf"`

4. **Async Gather**: `asyncio.gather(..., return_exceptions=True)`
   - A failed task is logged as a warning, not fatal
   - Continue with results from successful queries

If the reranker is enabled (`use_reranker`), each source fetches `2 × topk` candidates.

#### Deduplication

After all queries complete:
- Key = `chunk_id` (falls back to chunk text if no id)
- Keep only the first occurrence

#### Sorting & Reranking (`_merge_and_sort()`)

- `avg_similarity` = mean score across all deduplicated chunks (computed before reranking)
- Sort by `score` (descending)
- If `use_reranker`: `shared/reranker.rerank_chunks()` (Cohere via OpenRouter, `RERANKER_MODEL`), then keep top `rag_top_k` main chunks + top `CROSS_SECTOR_TOP_K` cross-sector chunks; a `reranker_debug.txt` is written to the run directory
- Return: `MergedRagResult(sorted_chunks, avg_similarity)`

### Key Files

- **`coordinator/pipeline.py`** → `_retrieve_all()`, `_merge_and_sort()`, `_retrieve_and_merge()`, `_query_sector_rag()`, `_query_pdf_rag()`
- **`mcp_servers/pdf_rag/indexer.py`** → `index_pdf()`, `query_pdf()`, `query_sector()`
- **`shared/opensearch_utils.py`** → client, index lifecycle, hybrid/cosine query builders, RRF pipeline
- **`shared/pdf_parsers/`** → `get_parser()` selects `docling` | `pypdf` | `llm` (`PDF_PARSER_STRATEGY`)
- **`shared/embedder.py`** → query/document embeddings (OpenRouter)
- **`shared/reranker.py`** → optional reranking
- **`shared/schemas.py`** → `RagChunk`, `MergedRagResult`, `SourceType` enum

### Data Structures

| Name | Type | Purpose |
|------|------|---------|
| Input | `PipelineRequest` | Query + sector + PDF list |
| Intermediate | `list[RagChunk]` | Retrieved chunks (before dedup/sort) |
| Output | `MergedRagResult` | Deduplicated, sorted chunks + average score |

### Configuration

- **`RAG_TOP_K = 25`**: Chunks retrieved per source (override: `rag_top_k`)
- **`CROSS_SECTOR_ID = "produktuebergreifende_kriterien"`**, **`CROSS_SECTOR_TOP_K = 10`**
- **`OPENSEARCH_SEARCH_MODE = "hybrid"`**: `hybrid` (BM25 + kNN via RRF) or `cosine` (override: `search_mode`)
- **`USE_RERANKER = False`**, **`RERANKER_MODEL = "cohere/rerank-4-pro"`** (override: `use_reranker`)
- **`MCP_URL`**: `http://{MCP_HOST}:8005/mcp`

### Error Handling

| Scenario | Behavior |
|----------|----------|
| A retrieval task raises | Log warning, skip that source |
| `pdf_rag` index missing (sector query) | Return no chunks |
| No sector and no PDFs | Warning; proceed with empty retrieval |
| Empty result set | `MergedRagResult(chunks=[], avg_similarity=0.0)`; Step 2 handles this |
| `skip_rag=True` | Steps 1–2 skipped; gap set to insufficient → web search |

### Example Flow

```
Query: "Nachhaltigkeitskriterien Hochbau", sector="bau", doclist=[projekt.pdf]

├─ query_sector_rag(sector_id="bau", topk=25)
│  └─ Returns: 25 chunks
│
├─ query_sector_rag(sector_id="produktuebergreifende_kriterien", topk=10)
│  └─ Returns: 10 chunks (metadata.cross_sector=True)
│
├─ query_pdf_rag(docpath=".../projekt.pdf", topk=25)
│  └─ Returns: 25 chunks (indexed on demand if needed)
│
├─ Dedup by chunk_id
│  └─ 57 unique chunks
│
└─ Sort by score (+ optional rerank)
   └─ MergedRagResult(chunks=[...], avg_similarity=...)
```

### Tracing

Retrieval spans (`coordinator.retrieve`, `mcp.query_sector_rag`, `mcp.query_uploading_pdf_rag`, and the MCP-side `pdf_rag.*` spans) record retrieved documents and scores in Phoenix.

---

## Step 2: Intelligence Gate

### What It Does

Decides whether the retrieved chunks contain sufficient information to answer the query. Uses a hybrid strategy:
- **Fast path 1**: If chunks empty → insufficient (immediately)
- **Fast path 2**: If average score ≥ threshold → sufficient (no LLM call)
- **Borderline**: If chunks exist but score is below threshold → ask the LLM

### How It Works

#### Decision Logic

```
Input: MergedRagResult(chunks, avg_similarity)

├─ chunks empty?
│  └─ YES → GapAnalysis(sufficient=False, reason="No chunks retrieved from any source")
│
├─ avg_similarity >= threshold?
│     threshold = HYBRID_GAP_THRESHOLD (0.2) in hybrid mode,
│                 GAP_THRESHOLD (0.75) in cosine mode
│                 (override: gap_threshold)
│  └─ YES → GapAnalysis(sufficient=True)
│
└─ Ask LLM
   ├─ Input: Original prompt + all merged chunks
   ├─ Question: "Enthält dieser Kontext ausreichende Informationen…?"
   ├─ Output: JSON {"sufficient": bool, "reason": str}
   └─ return GapAnalysis(...)
```

#### LLM Call (Borderline Case)

If triggered:
- **Model**: `coordinator_model` (default `COORDINATOR_MODEL`)
- **User Prompt** (German): Original query + all chunk texts joined by `---` + JSON answer instruction
- **Response Expected**: JSON object with `sufficient` (bool) and `reason` (str), parsed via `parse_llm_json`
- **Max Tokens**: 1500

**Error Handling in LLM Response**:
- JSON parse fails (`LLMParsingError`) → `sufficient=False` (conservative)
- Missing required field (`KeyError`) → `sufficient=False`
- Any other exception → `sufficient=False`

### Key Files

- **`coordinator/gap_analyzer.py`** → `analyze_gap()`
- **`coordinator/pipeline.py`** → `_step_gap_analysis()` (traced + SSE)
- **`shared/schemas.py`** → `GapAnalysis` model

### Data Structures

| Name | Type |
|------|------|
| Input | `MergedRagResult` |
| Output | `GapAnalysis` |

### Configuration

- **`HYBRID_GAP_THRESHOLD = 0.2`**: threshold on average RRF/hybrid score (hybrid mode)
- **`GAP_THRESHOLD = 0.75`**: threshold on average cosine similarity (cosine mode)
- **`COORDINATOR_MODEL`**: Model for borderline decisions (override: `coordinator_model`)

### Error Handling

| Scenario | Behavior |
|----------|----------|
| LLM call fails | Log error, default to `sufficient=False` |
| JSON parse error | Log warning, default to `sufficient=False` |
| No chunks available | Immediately return `sufficient=False` |

### Example Flows

#### Example 1: Borderline (LLM decides)
```
hybrid mode, avg_similarity = 0.12
├─ Check: 0.12 >= 0.2? NO
├─ Borderline: Ask LLM
├─ LLM: {"sufficient": true, "reason": "..."}
└─ GapAnalysis(sufficient=True)
```

#### Example 2: No Chunks
```
MergedRagResult(chunks=[], avg_similarity=0.0)
├─ Check: empty? YES
└─ GapAnalysis(sufficient=False, reason="No chunks retrieved from any source")
```

#### Example 3: Above Threshold (Automatic Pass)
```
hybrid mode, avg_similarity = 0.31
├─ Check: 0.31 >= 0.2? YES
└─ GapAnalysis(sufficient=True) [no LLM call]
```

### Outcome & Next Steps

- **`sufficient=True`** → Skip Step 3 (web search), go to Step 4 (extract pairs)
- **`sufficient=False`** → Proceed to Step 3 (web search)

---

## Step 3: Web Search if Insufficient

### What It Does

If gap analysis indicates insufficient local knowledge, performs web searches to find supplementary sources. Uses two modes:

1. **Raw Mode** (initial search, and extraction retries): Direct Tavily results, no synthesis
2. **Synthesis Mode** (verification retries): Tavily + LLM summary

All web results are indexed into the OpenSearch `web_rag` index (keyed by `analysis_id`) so that statement pairs can reference them by `chunk_id`.

### When It Happens

- **Initial**: If `gap.sufficient == False`, perform raw web search
- **Extraction retry** (Step 4): If extraction yields 0 pairs, perform another raw search
- **Verification retries** (Step 5 loop): If verification fails to reach `MIN_VERIFIED_PAIRS`, perform synthesis search with an optimized query

### How It Works

#### Initial Web Search (Raw Mode)

1. **Query Optimization** (LLM):
   ```
   optimize_query(
     original_prompt: str,
     failed_sources: [] (empty),
     retry_count: 1
   ) → str (optimized search query)
   ```
   - LLM receives: Original user query + "Kein vorheriger Suchversuch."
   - Generates: Single, precise search query (≤ `QUERY_MAX_CHARS` = 200 chars)
   - Up to `QUERY_OPTIMIZER_MAX_ATTEMPTS` (3) attempts to satisfy the length limit
   - If all attempts too long: truncate the shortest; if all fail: truncate the original prompt

2. **Search Execution**:
   ```
   _websearch_raw(query, max_results=tavily_max_results) → WebSearchRawResponse
   ```
   - MCP tool `websearch_raw` calls Tavily with `search_depth="basic"`
   - Returns up to `TAVILY_MAX_RESULTS` (8) results with title, URL, content excerpt, score
   - Each result is upserted into `web_rag`; `chunk_id = SHA-256(url + content[:64])[:12]`
   - Zero results: optimize query again (`retry_count=2`), retry once

3. **Error Handling**:
   - Missing API key / Tavily HTTP, timeout, or connection error → `NetworkError`

#### Synthesis Web Search (Retries in Step 5 Loop)

When the verification loop needs more pairs:

1. **Failed Source Analysis**:
   ```
   failed_sources = [
     FailedSource(url=..., statement=..., reason="URL unreachable (dead link)"),
     FailedSource(url=..., statement=..., reason="Page content does not semantically match the statement")
   ]
   ```

2. **Query Optimization** (LLM, on each retry):
   ```
   optimize_query(
     original_prompt: str,
     failed_sources: [...] (from previous round),
     retry_count: N
   ) → str
   ```
   - LLM sees: Which URLs failed and why
   - Generates: A different search query targeting better sources

3. **Synthesis Search**:
   ```
   _websearch_synthesis(query, max_results=5) → WebSearchSynthesisResponse
   ```
   - MCP tool `websearch_with_synthesis` calls Tavily with `search_depth="advanced"`
   - `COORDINATOR_MODEL` synthesizes one answer from the results (`max_tokens=1024`), using a German system prompt passed by the coordinator
   - Returns: `answer` + `sources` (titles/URLs); the answer is indexed into `web_rag` as a single chunk with its own `chunk_id`

4. **Result Handling**:
   - If synthesis parsing fails or the LLM errors: fallback answer built from Tavily results (Tavily quick answer if present)
   - No Tavily results → `answer="No web results found."`
   - New pairs are extracted from the synthesis chunk (Step 4)

### Key Files

- **`coordinator/pipeline.py`** → `_step_websearch()`, `_websearch_raw()`, `_websearch_synthesis()`
- **`coordinator/query_optimizer.py`** → `optimize_query()`
- **`mcp_servers/websearch/raw_search.py`** → Raw Tavily search
- **`mcp_servers/websearch/synthesis.py`** → `search_and_synthesise()`
- **`mcp_servers/web_rag/indexer.py`** → `index_web_results()`, `index_synthesis_result()`, `get_web_chunk()`, `delete_web_chunks()`

### Data Structures

| Name | Type | Purpose |
|------|------|---------|
| Input (raw) | `str` (query) | Search query string |
| Output (raw) | `WebSearchRawResponse` | Tavily results with `chunk_id`s |
| Input (synth) | `str` (query) | Optimized query |
| Output (synth) | `WebSearchSynthesisResponse` | Synthesis answer + sources + `chunk_id` |
| Intermediate | `list[FailedSource]` | Sources from previous round failures |

### Configuration

- **`TAVILY_API_KEY`**: API key for Tavily
- **`TAVILY_MAX_RESULTS = 8`**: raw-mode result count (override: `tavily_max_results`)
- **`QUERY_MAX_CHARS = 200`**, **`QUERY_OPTIMIZER_MAX_ATTEMPTS = 3`**
- **`COORDINATOR_MODEL`**: query optimization and synthesis
- Tavily parameters set by the coordinator:
  - `search_depth = "basic"` (raw) / `"advanced"` (synthesis)
  - `max_results = 5` (synthesis)

### Error Handling

| Scenario | Behavior |
|----------|----------|
| Tavily API fails | `NetworkError` raised in the MCP tool |
| Zero results (raw) | Optimize query and retry once |
| Zero results (synthesis) | Return "No web results found." with no sources |
| Query optimization fails | Shortest generated query (truncated) or truncated original prompt |
| Synthesis parsing fails | Log warning, fall back to Tavily-based answer |

### Example Flow: Initial Search

```
gap.sufficient = False

├─ optimize_query("Nachhaltigkeitskriterien Hochbau", [], retry_count=1)
│  └─ LLM generates: "Nachhaltige Beschaffung Hochbau Kriterien KBOB"
│
├─ _websearch_raw("Nachhaltige Beschaffung Hochbau Kriterien KBOB", max_results=8)
│  └─ Tavily returns results → indexed into web_rag (chunk_id per result)
│
└─ WebSearchRawResponse(query="...", results=[WebSearchResult(..., chunk_id="a1b2c3d4e5f6"), ...])
```

### Example Flow: Retry with Synthesis

```
Verification pass 1: verified=0, retry budget not exhausted

├─ failed_sources = [FailedSource(url="https://...", reason="Page content does not semantically match the statement")]
│
├─ optimize_query(prompt, failed_sources=[...], retry_count=1)
│  └─ LLM sees previous failure, generates a different query
│
├─ _websearch_synthesis(query, max_results=5)
│  └─ Tavily (advanced) → LLM synthesis → indexed into web_rag
│
└─ WebSearchSynthesisResponse(answer="...", sources=[...], chunk_id="...")
```

---

## Step 4: Extract Statement-Source Pairs

### What It Does

Converts all retrieved sources (RAG chunks + web results) into structured statement-source pairs. The LLM identifies discrete factual claims explicitly supported by the source text and returns the `chunk_id` of the supporting source; a deterministic backfill then attaches the chunk text.

### How It Works

#### Context Preparation

Builds a single context string containing all sources with metadata tags:

```
[SOURCE type=pdf path=data/sector_documents/bau/... chunk_id=3f9a1c2b7d10]
...chunk text...

[SOURCE type=web chunk_id=a1b2c3d4e5f6 url=https://... title='...']
...Tavily content...

[SOURCE type=web chunk_id=9e8d7c6b5a43]
...synthesis answer (only on verification retries)...
```

#### LLM Call (Statement Extraction)

- **Model**: `coordinator_model`
- **System Prompt** (German): Strict extraction rules:
  - Claims must be explicitly present (no inference)
  - Best single source per claim; `source_type` ∈ `web|pdf|internal`
  - Copy the `chunk_id` exactly from the `[SOURCE ...]` tag
  - At most `max_statement_pairs` (15) claims
- **User Prompt**: `Query: {prompt}\n\nContext:\n{context}`
- **Max Tokens**: 16,000
- **Expected Output**: JSON array of `{statement, source_type, chunk_id}`

#### JSON Parsing & Backfill

1. Parse JSON via `parse_llm_json(..., unwrap_array=True)` (handles fences/wrappers)
2. Empty array → `LLMParsingError`
3. Create `StatementPair` objects (auto-generated `pair_id`)
4. `_resolve_chunk_references()`:
   - pdf/internal: look up `chunk_id` in the in-memory chunk list → set `chunk_text` + `source_path`
   - web: look up `chunk_id` in `web_rag` (`get_web_chunk`) → set `chunk_text`
   - Unresolved ids are logged; the pair is kept without `chunk_text`

#### Retry on Zero Pairs (`_step_extract()`)

If extraction yields 0 pairs, and `retry_count < max_retries`: optimize query, run a new raw web search, and re-extract. The consumed `retry_count` is passed on to Step 5 (shared retry budget).

### Key Files

- **`coordinator/statement_extractor.py`** → `extract_statement_pairs()`, `_resolve_chunk_references()`
- **`coordinator/pipeline.py`** → `_step_extract()`, `_safe_extract()`
- **`shared/schemas.py`** → `StatementPair`
- **`shared/exceptions.py`** → `LLMParsingError`

### Data Structures

| Name | Type |
|------|------|
| Input | `prompt: str`, `chunks: list[RagChunk]`, `web_raw: WebSearchRawResponse \| None`, `web_synthesis: WebSearchSynthesisResponse \| None` |
| Output | `list[StatementPair]` |

### Configuration

- **`MAX_STATEMENT_PAIRS = 15`** (override: `max_statement_pairs`)
- **`COORDINATOR_MODEL`** (override: `coordinator_model`)

### Error Handling & Retry Strategy

| Scenario | Behavior |
|----------|----------|
| Extraction returns 0 pairs | New raw web search + re-extract (within `max_retries`) |
| JSON parsing fails / empty array | `LLMParsingError` → `_safe_extract` returns `[]` |
| Schema mismatch (`KeyError`/`ValueError`) | `LLMParsingError` → `[]` |
| No sources at all | Returns `[]` without an LLM call |

### Example Output

```python
[
  StatementPair(
    pair_id="a1b2c3d4",
    statement="...",
    source_type="web",
    chunk_id="a1b2c3d4e5f6",
    chunk_text="...Tavily content...",
    source_path=None
  ),
  StatementPair(
    pair_id="e5f6a7b8",
    statement="...",
    source_type="pdf",
    chunk_id="3f9a1c2b7d10",
    chunk_text="...chunk text...",
    source_path="data/sector_documents/bau/..."
  ),
  ...
]
```

---

## Step 5: Verify with Retry Loop

### What It Does

Verifies each extracted statement against its original source via the MCP tool `verify_statement_pairs`. Uses different verification strategies for web vs. PDF sources. Implements retry logic: if too few statements verify, performs a synthesis web search with an optimized query, extracts new statements, and tries again.

### How It Works

#### Verification Loop Structure (`_step_verify()`)

```
while True:
  1. Verify all current pairs (MCP: verify_statement_pairs)
  2. Separate into verified + rejected
  3. Check: verified >= min_verified_pairs? → BREAK (success)
  4. Check: retry_count >= max_retries? → BREAK (exhausted)
  5. Build FailedSource list from rejected, optimize query
  6. Web search (synthesis mode)
  7. Extract new pairs from RAG chunks + synthesis chunk
  8. If new pairs were extracted they REPLACE the current pairs; loop back to 1
```

#### MCP-side Batch Processing

- Per-run `overrides` are forwarded so `resolve()` inside the checker sees the same values
- Pairs are verified concurrently (semaphore `CHECKER_VERIFY_CONCURRENCY = 16`)
- Pairs whose LLM check raises `LLMParsingError` are retried once; if they fail again they are rejected with "LLM parsing failed after retry"
- Any other exception in a lane → rejected with "Verification error: ..."

#### Verification: Web Lane (`verify_web`)

For statements with `source_type="web"`:

0. **Resolve URL**: `chunk_id` → `web_rag` document → `url` (rejected if `chunk_id` missing, not found, or no URL)

1. **Ping Check**
   - Streaming GET (not HEAD; 10-second timeout, follows redirects)
   - Pass if: HTTP status < 400
   - Reject reason: "URL unreachable (dead link)"

2. **Semantic Similarity Check**
   - Fetch page (cached by URL; 15-second timeout); HTML via BeautifulSoup (script/style/nav/footer/header stripped), PDFs via pypdf; text capped at 8000 chars
   - Embed statement + first 4000 chars of page text, compute cosine similarity
   - Fail if: similarity < `semantic_similarity_threshold` (0.55)
   - Reject reason: "Page content does not semantically match the statement"

3. **LLM Verification** (per claim)
   - Model: `checker_model` (`CHECKER_MODEL`)
   - Source text truncated to `LLM_CHECKER_MAX_CHARS` (5000)
   - Strict (no inference)
   - Returns: `{"supported": bool, "confidence": float, "reason": str}`
   - Fail if: not supported (reason from the LLM)

#### Verification: PDF Lane (`verify_pdf`)

For statements with `source_type="pdf"` or `"internal"`:

1. **Semantic Grounding**
   - Embed statement + backfilled `chunk_text`, compute cosine similarity
   - Fail if: similarity < `pdf_chunk_similarity_threshold` (0.60)
   - Reject reason: "Statement not semantically grounded in the PDF chunk"

2. **LLM Verification** (same as web lane step 3)

#### Verification Output

- **Verified**: `VerificationResult(..., statement_true=True, confidence=<float>)`
- **Rejected**: `VerificationResult(..., statement_true=False, reason=<str>)`

### Key Files

- **`coordinator/pipeline.py`** → `_step_verify()`, `_verify()`
- **`mcp_servers/server.py`** → `verify_statement_pairs` tool (concurrency + retry)
- **`mcp_servers/checker/verifier.py`** → `route_pair()`, `verify_web()`, `verify_pdf()`
- **`mcp_servers/checker/ping_checker.py`** → URL reachability
- **`mcp_servers/checker/semantic_checker.py`** → Web semantic matching
- **`mcp_servers/checker/pdf_checker.py`** → PDF semantic grounding
- **`mcp_servers/checker/llm_checker.py`** → LLM verification per claim

### Data Structures

| Name | Type |
|------|------|
| Input | `list[StatementPair]` |
| Intermediate | `list[FailedSource]` (for retries) |
| Output | `(list[VerificationResult], list[StatementPair])` (verified, final pairs) |

### Configuration

- **`MIN_VERIFIED_PAIRS = 1`** (override: `min_verified_pairs`)
- **`MAX_RETRIES = 1`**: Total retry budget, shared with Step 4 (override: `max_retries`)
- **`SEMANTIC_SIMILARITY_THRESHOLD = 0.55`**: Web semantic match threshold
- **`PDF_CHUNK_SIMILARITY_THRESHOLD = 0.60`**: PDF grounding threshold
- **`LLM_CHECKER_MAX_CHARS = 5000`**: Source text cap for the LLM check
- **`CHECKER_VERIFY_CONCURRENCY = 16`**
- **`CHECKER_MODEL`** (override: `checker_model`)

### Error Handling

| Scenario | Behavior |
|----------|----------|
| Web chunk/URL not resolvable | Reject |
| URL unreachable | Reject "URL unreachable (dead link)" |
| Page fetch fails / empty | Semantic check fails → reject |
| Semantic match fails | Reject |
| LLM verification negative | Reject with LLM-provided reason |
| LLM response unparseable | Retry once, then reject |
| Other exception in lane | Reject "Verification error: ..." |
| Retries exhausted | Proceed with whatever was verified (possibly 0) |

### Example Flow: Single Verification Pass

```
Input: [StatementPair(statement="...", source_type="web", chunk_id="a1b2c3d4e5f6")]

├─ Route to web lane → resolve chunk_id → https://...
│
├─ Ping check: GET https://... → 200
│  └─ PASS
│
├─ Semantic check:
│  ├─ Fetch + extract text
│  ├─ Similarity: 0.58 >= 0.55? YES
│  └─ PASS
│
├─ LLM check:
│  ├─ Response: {"supported": false, "confidence": 0.95, "reason": "..."}
│  └─ FAIL
│
└─ VerificationResult(pair_id="...", statement="...", url="https://...", statement_true=False, reason="...")
```

### Example Flow: Retry Loop

```
Pass 1:
├─ Verify 10 pairs
├─ Verified: 0, Rejected: 10
├─ Check: 0 >= 1 (MIN)? NO
├─ Check: retry_count 0 >= 1 (MAX_RETRIES)? NO → RETRY
│
├─ optimize_query(prompt, failed_sources, retry_count=1)
├─ _websearch_synthesis(query) → synthesis chunk indexed in web_rag
└─ _safe_extract(prompt, merged.chunks, None, web_synth) → 8 new pairs (replace the old 10)

Pass 2:
├─ Verify 8 pairs
├─ Verified: 3, Rejected: 5
└─ Check: 3 >= 1 (MIN)? YES → BREAK → 3 verified statements
```

---

## Step 6: Persist Verified Statements

### What It Does

Saves all verified statements to a human-readable text file in the run directory.

### How It Works

1. **File Path**:
   ```
   filepath = run_ctx.run_dir / "verified.txt"
   # Example: data/outputs/20250317_143201_a3f9c1/verified.txt
   ```

2. **Header**:
   ```
   RAG Pipeline — Verified Statements
   Run ID : 20250317_143201_a3f9c1
   Prompt : ...
   Date   : 2025-03-17 14:32:45
   Count  : 3
   ==============================================================
   ```

3. **Statements** (numbered list):
   ```
   [1] ...statement...
       Source     : https://...          (only if url is set)
       Chunk ID   : a1b2c3d4e5f6         (only if chunk_id is set)
       Confidence : 0.92
   ```

4. **Write to Disk**: UTF-8 encoding

### Key Files

- **`coordinator/pipeline.py`** → `_persist_verified()`
- **`shared/run_tracer.py`** → `RunTracer` (owns `run_id` / `run_dir`)

### Data Structures

| Name | Type |
|------|------|
| Input | `list[VerificationResult]` (verified only) |
| Output | None (writes `verified.txt`) |

### Error Handling

| Scenario | Behavior |
|----------|----------|
| File write fails | Exception propagates (not caught) |
| Empty verified list | Creates file with count=0 |
| Missing confidence | Shows "N/A" |

---

## Step 7: Generate Structured Criteria (JSON)

### What It Does

Turns the verified statements into a JSON array of procurement criteria rows (Handlungsfelder + Zuschlagskriterien with Ambitionsniveaus). The concrete generator is chosen by a strategy factory.

### How It Works

1. **Resolve Strategy**: `resolve("generator_strategy", GENERATOR_STRATEGY)` (default `"standard"`)
2. **Factory**: `get_generator(strategy)` in `coordinator/generation/generator_base.py` returns a `BaseGenerator`
3. **Input Envelope**: `GeneratorInput(prompt, sector, verified, run_dir)` (experimental strategies use `chunks` + `web_raw` instead of `verified`)
4. **Generate**: `generator.generate(inp)` → JSON string
5. **Persist**: `generated.json` in the run directory (plus a `generator_*_prompt.txt`; ToT strategies also write `*_tree.txt` / `*_tree.html`)
6. **Return**: parsed rows → `PipelineOutput.structured_result`

#### StandardGenerator (`standard`)

- Single `coordinator_model` call; verified statements are numbered as facts in the user message
- Output row fields: `handlungsfeldId`, `handlungsfeld`, `kriteriumId`, `kategorieKriterium` (ZK/TS/EK/TB), `ausschreibungskriterium`, `ambitionsniveauBasis`, `ambitionsniveauGutePraxis`, `ambitionsniveauVorbild`, `fact_ids`
- `_inject_sources()` maps `fact_ids` deterministically to `quelle` and `chunk_ids`
- `_filter_unsourced_rows()` drops rows whose `quelle` is empty or not a verified source

#### Registered Strategies (`GeneratorStrategy`)

| Strategy | Class (module) | Input | Notes |
|----------|----------------|-------|-------|
| `standard` | `StandardGenerator` (`generator.py`) | verified pairs | Single LLM call |
| `experimental` | `ExperimentalGenerator` (`generator_experimental.py`) | raw chunks + web | Single call, chunks numbered as `[FAKT N]` |
| `tot_bfs` | `TotBeamDependentContextBfsGenerator` (`generator_tot_bfs.py`) | raw chunks + web | 3-level BFS: HF → Kriterien → Ambitionsniveaus, beam search |
| `tot_bfs_reverse` | `ReverseTotBfsGenerator` (`generator_tot_reverse.py`) | raw chunks + web | Bottom-up BFS: Kriterien → Ambitionsniveaus → HF clustering |
| `tot_bfs_bundled` | `TotBfsBundledGenerator` (`generator_tot_bfs_bundled_generation.py`) | raw chunks + web | Same BFS with LLM calls bundled per HF |
| `tot_dfs` | `TotDfsGenerator` (`generator_tot_dfs.py`) | raw chunks + web | Sequential DFS with DPTS-style adaptive thresholds |
| `cot_topdown` | `CotTopDownGenerator` (`generator_cot_topdown.py`) | raw chunks + web | Single call, HF → Kriterien → Ambitionsniveaus reasoning |
| `cot_bottomup` | `CotBottomUpGenerator` (`generator_cot_bottomup.py`) | raw chunks + web | Single call, Kriterien → Ambitionsniveaus → HF reasoning |

Shared ToT helpers (fact store, source injection, adaptive thresholds, parallel LLM dispatch) live in `generator_tot_common.py`. All strategies except `standard` form the `EXPERIMENTAL_FAMILY` and are meant to run through the experimental streaming flow; ToT generators run `asyncio` internally, so use `/run-pipeline-stream` for them.

### Key Files

- **`coordinator/pipeline.py`** → `_step_generate_json()`
- **`coordinator/generation/generator_base.py`** → `GeneratorStrategy`, `EXPERIMENTAL_FAMILY`, `GeneratorInput`, `BaseGenerator`, `get_generator()`
- **`coordinator/generation/*.py`** → strategy implementations; prompts in `coordinator/generation/prompts/`

### Data Structures

| Name | Type |
|------|------|
| Input | `GeneratorInput` |
| Output | `list[dict]` (criteria rows) |

### Error Handling

| Scenario | Behavior |
|----------|----------|
| Empty / unparseable LLM response | `LLMParsingError` propagates |
| Unknown strategy | `ValueError` from `get_generator()` |
| `standard` without verified pairs | `ValueError` |
| Rows without a verified source | Dropped by `_filter_unsourced_rows()` |

### Configuration

- **`GENERATOR_STRATEGY = "standard"`** (override: `generator_strategy`)
- **ToT parameters** in `config.py`: `TOT_*` (BFS / bundled), `RTOT_*` (reverse), `DFS_*` (DFS), plus shared `TOT_EXPLOIT_THRESHOLD`, `TOT_EXPLORE_THRESHOLD`, `TOT_L1_TEMPERATURE`; most are exposed as per-run overrides in `shared/configurable_params.py`

### Excel Export (legacy)

`formatter/excel_formatter.py` (`format_excel()`) and `formatter/schema_validator.py` (`validate_schema()`) still exist but are not called by the pipeline; `GET /download/{filename}` serves `.xlsx` files from `OUTPUT_PATH` if present.

---

## Experimental Pipeline (Generate-then-Verify)

### What It Does

`coordinator/pipeline_stream_experimental.py` → `run_pipeline_stream_experimental()`. Used by `POST /run-pipeline-stream` when `overrides.generator_strategy` is in `EXPERIMENTAL_FAMILY`. Shares Steps 1–3 with the standard pipeline, then generates criteria directly from raw chunks and verifies the generated rows afterwards.

### How It Works

1. Retrieval, gap analysis, web search (same step functions as the standard pipeline)
2. **Generate**: `get_generator(strategy).async_generate(GeneratorInput(prompt, sector, chunks=merged.chunks, web_raw=web_raw, run_dir))`
3. **Row Verification** (`coordinator/row_verifier.py` → `verify_rows()`):
   - `fetch_chunks_by_ids()` batch-fetches all `chunk_ids` referenced by rows from `pdf_rag` and `web_rag`
   - Per row, `CHECKER_MODEL` judges whether the criterion content (not the Ambitionsniveaus) is grounded in its chunks; concurrency `ROW_VERIFY_CONCURRENCY = 8`
   - Rows without resolvable chunks are marked ungrounded
4. **Filter**: only grounded rows are returned in `structured_result`; all `RowVerificationResult`s are returned as `row_verifications` in the `complete` event

### SSE Event Sequence

```
retrieval → gap_analysis → web_search → generation → row_verification → token_usage → complete
```

---

## Evaluation (LLM-as-a-Judge)

### What It Does

`POST /run-evaluation` → `coordinator/evaluation.py` → `run_evaluation(EvaluationRequest)`. Scores generated rows independently of a pipeline run.

### How It Works

1. Collect all `chunkIds` from the incoming rows and batch-fetch their texts via `coordinator.row_verifier.fetch_chunks_by_ids`
2. Per row (concurrency `EVALUATION_CONCURRENCY = 5`): one LLM call with the row (chunk refs stripped) + its source chunks (each truncated to `LLM_CHECKER_MAX_CHARS`), scoring five dimensions on a 1–5 scale:
   - `fachliche_korrektheit_relevanz`
   - `vollstaendigkeit_beschreibung`
   - `nachweisbarkeit_ueberpruefbarkeit`
   - `sprachliche_formale_qualitaet`
   - `faktenbasiertheit` (grounding against source chunks; `null` if no chunks available)
3. Failed rows are retried once; rows that fail twice are `None`
4. Concurrently, `coordinator/table_similarity.py` → `evaluate_table_similarity()` makes a single LLM call over all rows and returns `TableSimilarityResult(diversitaetsscore: 1–5, begruendung)`
5. Returns `{"rows": [...], "table_similarity": {...} | None}`; the endpoint responds with `{"evaluation_result": rows, "table_similarity": ...}`

### Configuration

- **`EVALUATION_MODEL`** (default `anthropic/claude-haiku-4-5`; `EvaluationRequest.model` overrides it)
- **`EVALUATION_CONCURRENCY = 5`**, **`LLM_CHECKER_MAX_CHARS = 5000`**

---

## Cross-Cutting Concepts

### Asynchronous Execution

The pipeline uses async/await for I/O-bound operations:

- **Step 1**: `asyncio.gather()` parallelizes sector, cross-sector, and PDF queries
- **Step 3**: async MCP calls; Tavily via `httpx.AsyncClient`
- **Step 5**: the MCP `verify_statement_pairs` tool verifies pairs concurrently (semaphore)
- **Streaming**: `run_pipeline_stream()` runs sync steps (gap analysis, generation) in a thread-pool executor with copied ContextVars so the SSE queue can be drained while they block
- **Overall**: `async def run_pipeline()` opens one `fastmcp.Client` per run (stored in a ContextVar)

### MCP Server Architecture

Retrieval, web search, and verification are accessed via HTTP calls to a unified FastMCP server (`mcp_servers/server.py`, streamable HTTP):

```
FastAPI Server (localhost:8000)
    ↓
fastmcp.Client (coordinator)
    ↓ HTTP (MCP_URL)
MCP Server (localhost:8005)
    ├─ Tool: websearch_raw
    ├─ Tool: websearch_with_synthesis
    ├─ Tool: index_pdf
    ├─ Tool: query_sector_rag
    ├─ Tool: query_pdf_rag
    └─ Tool: verify_statement_pairs
```

The MCP server warms up the embedder on start (`shared.embedder.warm_up()`).

**Benefits**:
- Single entry point for tools
- Protocol-based, language-agnostic
- Easier to scale or replace tools
- Centralized logging/monitoring

### HTTP Endpoints (FastAPI)

- `routes/pipeline.py`: `POST /run-pipeline`, `POST /run-pipeline-stream`, `POST /run-evaluation`, `POST /upload-document`, `POST /upload-sector-document`, `POST /cleanup-documents`, `POST /cleanup-web-chunks`, `GET /download/{filename}`
- `routes/chunks.py`: `GET /chunks/{chunk_id}`, `GET /chunks/{chunk_id}/pdf`, `GET /chunks/{chunk_id}/image`
- `main.py`: `GET /config-schema`, `GET /openrouter-models`, `GET /health`, `POST /clean-output`
- `dev_routes.py` (`/dev`): `GET /dev/ping-embedder`, `POST /dev/inspect-pdf`, `POST /dev/enrich-image-tables`

### Tracing & Observability

Every pipeline execution runs inside a `RunTracer` (`shared/run_tracer.py`), which creates the run directory and owns the root `pipeline.run` OTel span. Step functions carry `@traced` decorators (`shared/tracing.py`) and nest automatically:

```python
with RunTracer(request.prompt, parent_span=parent_span) as run_ctx:
    request.run_dir = run_ctx.run_dir
    # ... @traced step functions ...
    run_ctx.close(verified_count=..., total_pairs=...)
```

- Phoenix is initialized in both FastAPI and MCP processes (`shared/phoenix_setup.py`); httpx instrumentation joins coordinator and MCP spans into one trace
- Run artefacts: `data/outputs/{run_id}/` — `verified.txt`, `generated.json`, generator prompt/tree files, `reranker_debug.txt` (if reranking)
- Token usage: accumulated per run in `shared/llm_client.py` (emitted as a `token_usage` SSE event) and persisted to `data/token_usage.json` (`shared/token_counter.py`)

### SSE Streaming

`@sse_step` (`shared/sse_decorator.py`) emits `step_start` / `step_complete` events around step functions; `emit_sse()` (`shared/sse_context.py`) pushes `progress` events onto a per-run queue. Streams start with `run_started` and end with `complete` (or `error`).

### Error Handling Strategy

| Error Type | Handling | Example |
|-----------|----------|---------|
| **Partial Failure** | Log + continue with partial results | 1 of 3 retrieval tasks fails → use the other 2 |
| **Parse Error** | Log + use conservative default or retry | Gap JSON parse error → `sufficient=False` |
| **Verification error** | Reject the pair | Page fetch fails → pair rejected |
| **Fatal** (config, I/O) | Propagate exception | Missing Tavily key → `NetworkError` |

**Conservative Defaults**:
- When unsure about sufficiency → assume insufficient (trigger web search)
- When unsure about verification → assume unverified (reject pair)
- When generated rows lack a verified source → drop them

### Logging

All components log via `shared/logging_config.py` (`get_logger(name)`), with level from `LOG_LEVEL` and long tool outputs truncated to `LOG_MAX_OUTPUT_CHARS`.

---

## Configuration Reference

All defaults are centralized in `config.py`. User-facing per-run overrides are declared in `shared/configurable_params.py` (served via `GET /config-schema`) and resolved with `resolve(key, default)`.

### Pipeline Thresholds

| Parameter | Default | Purpose |
|-----------|---------|---------|
| `GAP_THRESHOLD` | 0.75 | Avg cosine cutoff for "sufficient" (cosine mode) |
| `HYBRID_GAP_THRESHOLD` | 0.2 | Avg hybrid/RRF score cutoff (hybrid mode) |
| `MIN_VERIFIED_PAIRS` | 1 | Minimum verified statements for success |
| `MAX_RETRIES` | 1 | Retry budget (extraction + verification loop) |
| `SEMANTIC_SIMILARITY_THRESHOLD` | 0.55 | Web semantic match threshold |
| `PDF_CHUNK_SIMILARITY_THRESHOLD` | 0.60 | PDF grounding threshold |
| `QUERY_MAX_CHARS` | 200 | Max length for optimized search query |
| `QUERY_OPTIMIZER_MAX_ATTEMPTS` | 3 | LLM attempts to satisfy the length limit |
| `MAX_STATEMENT_PAIRS` | 15 | Max extracted claims per extraction |
| `TAVILY_MAX_RESULTS` | 8 | Raw web search result count |
| `LLM_CHECKER_MAX_CHARS` | 5000 | Source text cap for LLM checks / evaluation |
| `CHECKER_VERIFY_CONCURRENCY` | 16 | Concurrent statement verifications |
| `ROW_VERIFY_CONCURRENCY` | 8 | Concurrent row verifications (experimental) |
| `EVALUATION_CONCURRENCY` | 5 | Concurrent evaluation calls |

### Data Paths

| Variable | Default | Purpose |
|----------|---------|---------|
| `INTERNAL_DOCS_PATH` | `data/internal_docs/` | Internal PDFs |
| `USER_UPLOADS_PATH` | `data/user_uploads/` | User-uploaded PDFs |
| `SECTOR_DOCS_PATH` | `data/sector_documents/` | Per-sector PDFs (`{sector_id}/`) |
| `OUTPUT_PATH` | `data/outputs/` | Per-run directories (`{run_id}/`) |
| `TRACES_PATH` | `data/traces/` | Defined but not used by the pipeline |

### Model Selection

All models are OpenRouter model IDs.

| Variable | Default | Purpose |
|----------|---------|---------|
| `COORDINATOR_MODEL` | `anthropic/claude-sonnet-4-5` | Gap analysis, extraction, optimization, synthesis, generation |
| `CHECKER_MODEL` | `anthropic/claude-haiku-4-5` | Per-claim and per-row verification |
| `EVALUATION_MODEL` | `anthropic/claude-haiku-4-5` | LLM-as-a-judge evaluation |
| `VISION_MODEL` | `anthropic/claude-haiku-4.5` | Image-table description during ingestion (`EMBED_IMAGE_TABLES`) |
| `PDF_PARSER_LLM_MODEL` | `VISION_MODEL` | OCR for `PDF_PARSER_STRATEGY="llm"` |
| `EMBEDDING_MODEL` | `qwen/qwen3-embedding-0.6b` | Embeddings (`EMBEDDING_DIMENSIONS=4096`) |
| `RERANKER_MODEL` | `cohere/rerank-4-pro` | Optional reranking (`USE_RERANKER`) |
| `GENERATOR_STRATEGY` | `standard` | Criteria generator |

### API Keys & Endpoints

| Variable | Required | Purpose |
|----------|----------|---------|
| `OPENROUTER_API_KEY` | Yes | All LLM, embedding, and rerank calls |
| `TAVILY_API_KEY` | For web search | Tavily API key |
| `OPENSEARCH_HOST` / `OPENSEARCH_PORT` | No (localhost / 9200) | OpenSearch connection (`OPENSEARCH_USER`, `OPENSEARCH_PASSWORD` optional) |
| `MCP_HOST` | No (default: localhost) | MCP server host (e.g. "mcp-server" in Docker) |
| `MCP_PORT` | — (8005, hard-coded) | MCP server port |
| `MCP_URL` | No (derived) | `http://{MCP_HOST}:{MCP_PORT}/mcp` |
| `PHOENIX_ENABLED` / `PHOENIX_ENDPOINT` / `PHOENIX_PROJECT_NAME` | No | Tracing (`true`, `http://localhost:6006/v1/traces`, `rag-pipeline`) |

### Logging

| Variable | Default | Purpose |
|----------|---------|---------|
| `LOG_LEVEL` | `"INFO"` | Log level: DEBUG \| INFO \| WARNING \| ERROR |
| `LOG_MAX_OUTPUT_CHARS` | 800 | Truncate tool outputs in logs |

### RAG Parameters

| Variable | Default | Purpose |
|----------|---------|---------|
| `RAG_TOP_K` | 25 | Chunks retrieved per source |
| `CROSS_SECTOR_TOP_K` | 10 | Cross-sector chunks |
| `OPENSEARCH_SEARCH_MODE` | `hybrid` | `hybrid` or `cosine` |
| `OPENSEARCH_PDF_INDEX` / `OPENSEARCH_WEB_INDEX` | `pdf_rag` / `web_rag` | Index names |
| `PDF_PARSER_STRATEGY` | `docling` | `docling` \| `pypdf` \| `llm` |
| `CHUNK_SIZE` | 1000 | Max tokens per chunk (tiktoken `cl100k_base`) |
| `CHUNK_OVERLAP` | 100 | Token overlap between chunks |
| `MIN_TOKENS_PER_CHUNK` / `MIN_CHUNK_CHARS` | 20 / 50 | Noise filters for tiny chunks |

---

## Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│ User Query + sector + Document List                                     │
└──────────────────────────────┬──────────────────────────────────────────┘
                               │
                        ┌──────▼──────┐
                        │   STEP 1    │ Parallel RAG Retrieval (OpenSearch)
                        │ _retrieve_  │ - Sector + cross-sector query
                        │ all()       │ - PDF queries (1 per file)
                        └──────┬──────┘ - Dedup by chunk_id, sort, (rerank)
                               │
                        ┌──────▼──────────────┐
                        │  MergedRagResult    │
                        │  (chunks[], avg_sim)│
                        └──────┬──────────────┘
                               │
                        ┌──────▼────────┐
                        │   STEP 2      │ Intelligence Gate
                        │ analyze_gap() │ - Empty? → insufficient
                        │               │ - Score ≥ threshold? → sufficient
                        └──────┬────────┘ - Borderline? Ask LLM
                               │
                    ┌──────────┴──────────┐
                    │                     │
         sufficient=TRUE            sufficient=FALSE
                    │                     │
           [Skip web search]       ┌──────▼───────┐
                    │              │   STEP 3     │ Web Search
                    │              │ optimize_    │ - Optimize query [LLM]
                    │              │ query() +    │ - Tavily raw search
                    │              │ websearch_   │ - Index into web_rag
                    │              │ raw()        │
                    │              └──────┬───────┘
                    └──────────┬──────────┘
                               │
              ┌────────────────┴─────────────────┐
              │ standard strategy                │ experimental family (SSE only)
              │                                  │
       ┌──────▼──────┐                    ┌──────▼──────────┐
       │   STEP 4    │ Extract Pairs      │ Generate from   │
       │ extract_    │ [LLM] + backfill   │ raw chunks      │
       │ statement_  │                    │ (strategy)      │
       │ pairs()     │                    └──────┬──────────┘
       └──────┬──────┘                           │
              │                           ┌──────▼──────────┐
       ┌──────▼─────────────────────┐     │ verify_rows()   │
       │   STEP 5: VERIFY LOOP      │     │ keep grounded   │
       │ Web: Ping → Semantic → LLM │     └──────┬──────────┘
       │ PDF: Semantic → LLM        │            │
       │ verified ≥ MIN? → BREAK    │            │
       │ retries ≥ MAX? → BREAK     │            │
       │ else: optimize + synthesis │            │
       │   → new pairs → loop       │            │
       └──────┬─────────────────────┘            │
              │                                  │
       ┌──────▼──────┐                           │
       │   STEP 6    │ verified.txt              │
       └──────┬──────┘                           │
              │                                  │
       ┌──────▼──────┐                           │
       │   STEP 7    │ get_generator(strategy)   │
       │ _step_      │ → generated.json          │
       │ generate_   │                           │
       │ json()      │                           │
       └──────┬──────┘                           │
              │                                  │
              └────────────────┬─────────────────┘
                               │
                    ┌──────────▼──────────┐
                    │ structured_result   │
                    │ (criteria rows)     │
                    └─────────────────────┘
```

---

## Summary: End-to-End Example

**Input**:
- Query: "Nachhaltigkeitskriterien für Hochbau"
- Sector: `bau`; Documents: [`projekt.pdf`]
- Strategy: `standard`

**Step 1 - RAG Retrieval**:
- Sector `bau` → 25 chunks; cross-sector → 10 chunks; `projekt.pdf` → 25 chunks
- Merged after dedup by `chunk_id`, sorted by hybrid score

**Step 2 - Intelligence Gate**:
- Average hybrid score below 0.2 → borderline
- LLM decides `sufficient=False`

**Step 3 - Web Search**:
- Optimize query → Tavily raw search (≤ 8 results) → indexed into `web_rag`

**Step 4 - Extract Pairs**:
- Context: chunks + web results with `[SOURCE ... chunk_id=...]` tags
- LLM returns ≤ 15 pairs; chunk text backfilled by `chunk_id`

**Step 5 - Verify Loop**:
- Pass 1: e.g. 6 verified, 9 rejected → 6 ≥ 1 → success

**Step 6 - Persist**:
- `data/outputs/{run_id}/verified.txt`

**Step 7 - Generate**:
- `StandardGenerator` → criteria rows with `quelle` / `chunk_ids`; unsourced rows dropped
- `data/outputs/{run_id}/generated.json`

**Output**:
- `PipelineOutput(verified_pairs, verified_count, total_pairs, structured_result)`
- Rows can subsequently be scored via `POST /run-evaluation`

---

## Key Takeaways

1. **Deterministic by Design**: Explicit steps, named LLM decision points, reproducible behavior
2. **Named LLM Calls**: gap analysis, query optimization, statement extraction, web synthesis, generation (plus per-claim verification, row verification, and evaluation)
3. **Two Verification Lanes**: Web sources (ping + semantic + LLM) vs PDF sources (semantic + LLM)
4. **Retry Intelligence**: Failed sources feed into query optimization for smarter retries
5. **Full Traceability**: Every statement and generated row links back to an OpenSearch `chunk_id`
6. **Pluggable Generation**: Eight generator strategies behind one factory; non-standard strategies use generate-then-verify
7. **Configuration-Driven**: Defaults in `config.py`, per-run overrides via `shared/configurable_params.py`
8. **Graceful Degradation**: Partial failures (one source can't be queried) don't break the pipeline
