# RAG Verification Pipeline — API Endpoints

**Base URL**: `http://localhost:8000`
**Framework**: FastAPI
**Title**: RAG Verification Pipeline (version `0.1.0`)

Routes are defined in `main.py`, `routes/pipeline.py`, `routes/chunks.py` and `dev_routes.py`. Request/response models live in `shared/schemas.py`.

---

## Endpoints

### 1. `POST /run-pipeline`

Run the full RAG → verification → generation pipeline (non-streaming).

**Request Body** (`application/json`) — `PipelineRequest`:

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `prompt` | `string` | Yes | — | User query / compliance question |
| `analysis_id` | `int` | Yes | — | Caller-provided ID tying web chunks + PDF docs to this analysis lifecycle (used by `/cleanup-web-chunks`) |
| `doclist` | `list[string]` | No | `[]` | Absolute file paths to user-uploaded PDFs |
| `skip_rag` | `bool` | No | `false` | Skip RAG retrieval, use only web search |
| `sector` | `string \| null` | No | `null` | Restrict sector RAG to a specific sector ID |
| `overrides` | `dict[string, int \| string]` | No | `{}` | Per-request overrides; keys match `key` in `GET /config-schema` |

**Response** (`application/json`) — `PipelineOutput`:

```json
{
  "verified_pairs": [
    {
      "pair_id": "string",
      "statement": "string",
      "url": "string | null",
      "source_path": "string | null",
      "chunk_id": "string | null",
      "statement_true": true,
      "confidence": 0.95,
      "reason": "string | null"
    }
  ],
  "verified_count": 3,
  "total_pairs": 5,
  "structured_result": [{}]
}
```

| Field | Type | Description |
|-------|------|-------------|
| `verified_pairs` | `list[VerificationResult]` | Verification result for each claim |
| `verified_count` | `int` | Number of verified (true) statements |
| `total_pairs` | `int` | Total statement pairs extracted |
| `structured_result` | `list[dict]` | Generated criteria rows (JSON) |

`VerificationResult` fields:

| Field | Type | Description |
|-------|------|-------------|
| `pair_id` | `string` | UUID-based identifier |
| `statement` | `string` | The verified statement |
| `url` | `string \| null` | URL (web-sourced statements only) |
| `source_path` | `string \| null` | File path (PDF/internal sources only) |
| `chunk_id` | `string \| null` | Stable chunk identity from OpenSearch |
| `statement_true` | `bool` | Verification result |
| `confidence` | `float \| null` | Confidence score (only when `statement_true=true`) |
| `reason` | `string \| null` | Reason for failure (only when `statement_true=false`) |

---

### 2. `POST /run-pipeline-stream`

Same as `/run-pipeline` but streams progress as Server-Sent Events.

**Request Body**: identical to `/run-pipeline`

The pipeline variant is chosen from `overrides.generator_strategy` (unknown values fall back to `standard`):
- `standard` → `coordinator/pipeline_stream.py`
- `experimental`, `tot_bfs`, `tot_bfs_reverse`, `tot_bfs_bundled`, `tot_dfs`, `cot_topdown`, `cot_bottomup` → `coordinator/pipeline_stream_experimental.py`

**Response**: `text/event-stream`

Headers returned:
- `Cache-Control: no-cache`
- `X-Accel-Buffering: no`

Each event is `data: <json>\n\n` with:

| Field | Type | Description |
|-------|------|-------------|
| `type` | `string` | `"run_started"` \| `"step_start"` \| `"step_complete"` \| `"progress"` \| `"token_usage"` \| `"complete"` \| `"error"` |
| `message` | `string` | Human-readable progress message |
| `step` | `string` | Step identifier (e.g. `"retrieval"`, `"generation"`, `"row_verification"`); omitted when not set |
| `data` | `dict` | Additional data; omitted when empty |

Notable `data` payloads:
- `run_started`: `{"run_id": "..."}`
- `token_usage`: `{"input_tokens", "output_tokens", "total_tokens", "cached_tokens", "cache_write_tokens", "cost_usd"}`
- `complete` (standard): `{"structured_result": [...]}`
- `complete` (experimental family): `{"structured_result": [...], "row_verifications": [RowVerificationResult, ...]}` where `RowVerificationResult` = `{kriterium_id, handlungsfeld_id, grounded, confidence, reason, chunk_ids_checked, chunk_ids_missing}`

---

### 3. `POST /run-evaluation`

Run LLM-as-a-Judge evaluation (`coordinator/evaluation.py`) on generated criteria rows. Each row is scored on five dimensions (1–5, German prompt); in parallel, a single table-level diversity score is computed (`coordinator/table_similarity.py`).

**Request Body** (`application/json`) — `EvaluationRequest`:

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `analysis_id` | `string` | Yes | — | Identifier for the analysis |
| `model` | `string \| null` | No | `null` | Override `EVALUATION_MODEL` (used for row and table scoring) |
| `rows` | `list[dict]` | No | `[]` | Generated criteria rows. Each row should carry `chunkIds` so source chunks can be fetched for the grounding dimension |

**Response** (`application/json`):

```json
{
  "evaluation_result": [
    {
      "handlungsfeld_id": "string",
      "kriterium_id": "string",
      "bewertungen": {
        "fachliche_korrektheit_relevanz": { "score": 4, "begruendung": "string" },
        "vollstaendigkeit_beschreibung": { "score": 3, "begruendung": "string" },
        "nachweisbarkeit_ueberpruefbarkeit": { "score": 3, "begruendung": "string" },
        "sprachliche_formale_qualitaet": { "score": 4, "begruendung": "string" },
        "faktenbasiertheit": { "score": 2, "begruendung": "string" }
      },
      "verbesserungsvorschlag": "string | null"
    }
  ],
  "table_similarity": {
    "diversitaetsscore": 4,
    "begruendung": "string"
  }
}
```

- `evaluation_result` is aligned with the input `rows`; an entry is `null` if both evaluation attempts for that row failed.
- `faktenbasiertheit.score` is `null` when no source chunks are available for the row.
- `table_similarity` is `null` if the table-level call fails. `diversitaetsscore`: 5 = broad themes, 1 = strongly redundant.

Scores range from 1 (insufficient) to 5 (excellent).

---

### 4. `POST /upload-document`

Save an uploaded PDF to `data/user_uploads/` as `{uuid}_{filename}`.

**Request Body**: `multipart/form-data` with `file`

**Response**:
```json
{ "path": "/abs/path/to/data/user_uploads/<uuid>_<filename>.pdf" }
```

---

### 5. `POST /upload-sector-document`

Save a PDF into `data/sector_documents/{sector_id}/{uuid}_{filename}` and optionally index it into OpenSearch (`pdf_rag`).

**Request Body**: `multipart/form-data`

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `file` | file | Yes | — | PDF file |
| `sector_id` | `string` | Yes | — | Must match `[a-zA-Z0-9_\-]+` |
| `ingest` | `bool` | No | `true` | Parse, chunk, embed and index immediately |

**Response** — `SectorUploadResponse`:
```json
{ "path": "string", "chunks_indexed": 42 }
```
- `400`: missing or invalid `sector_id`

---

### 6. `POST /cleanup-documents`

Delete PDFs from disk and remove their chunks from the `pdf_rag` index. Only paths under `data/user_uploads/` or `data/sector_documents/` are processed; others are skipped.

**Request Body** — `CleanupRequest`:
```json
{ "docpaths": ["string"] }
```

**Response**:
```json
{ "status": "ok", "cleaned": 1, "skipped": ["string"] }
```

---

### 7. `POST /cleanup-web-chunks`

Delete all web search chunks for an `analysis_id` from the `web_rag` index.

**Request Body** — `CleanupWebRequest`:
```json
{ "analysis_id": 123 }
```

**Response**:
```json
{ "status": "ok", "deleted": 17, "analysis_id": 123 }
```

---

### 8. `POST /clean-output`

Strip internal `(Chunk XYZ)` references from all string fields of each row.

**Request Body**: JSON array of row objects (`list[dict]`)

**Response**: the same array with chunk references removed.

---

### 9. `GET /download/{filename}`

Download a file from `data/outputs/`.

**Path Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `filename` | `string` | File name relative to `data/outputs/` |

**Response**:
- `200`: `FileResponse` with `Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
- `400`: `{ "detail": "Invalid filename" }` — path escapes the output directory
- `404`: `{ "detail": "File not found" }`

---

### 10. `GET /chunks/{chunk_id}`

Return stored metadata for a chunk. Searches `pdf_rag`, then `web_rag`.

**Response** (PDF chunk):
```json
{
  "chunk_id": "string",
  "source_type": "pdf",
  "source": "string",
  "page_number": 3,
  "section_heading": "string",
  "element_type": "string",
  "is_image_table": false,
  "metadata": {},
  "text": "string",
  "cleaned_text": "string"
}
```

**Response** (web chunk):
```json
{
  "chunk_id": "string",
  "source_type": "web",
  "url": "string",
  "title": "string",
  "content": "string",
  "score": 0.8,
  "analysis_id": 123,
  "query": "string",
  "indexed_at": "string"
}
```
- `404`: chunk not found

---

### 11. `GET /chunks/{chunk_id}/pdf`

Stream the source PDF of a `pdf_rag` chunk (`application/pdf`).
- `403`: stored path resolves outside the project root
- `404`: chunk or file not found

---

### 12. `GET /chunks/{chunk_id}/image`

Serve the table screenshot PNG (`metadata.image_path`) of an image-table chunk (`image/png`).
- `403`: stored path resolves outside the project root
- `404`: no image for chunk, or file not found

---

### 13. `GET /config-schema`

Return the registry of user-configurable pipeline parameters (`CONFIGURABLE_PARAMS` in `shared/configurable_params.py`). Used by the frontend to render the Advanced Settings form.

**Response** (`application/json`):

```json
{
  "params": [
    {
      "key": "string",
      "label": "string",
      "default": "int | float | bool | string",
      "type": "\"select\" | \"boolean\" (absent for numeric)",
      "options": ["string"],
      "min": "number (numeric only)",
      "max": "number (numeric only)",
      "help": "string",
      "show_when": "{key, value} | [{key, value}, ...] (optional)"
    }
  ]
}
```

General parameters (defaults come from `config.py`):

| Key | Type | Range / Options | Description |
|-----|------|-----------------|-------------|
| `coordinator_model` | `select` | — | OpenRouter model for statement extraction and JSON generation |
| `checker_model` | `select` | — | OpenRouter model for LLM-based statement verification |
| `rag_top_k` | numeric | 1–150 | Chunks fetched per RAG source |
| `max_statement_pairs` | numeric | 1–100 | Max claims extracted per LLM pass |
| `tavily_max_results` | numeric | 1–10 | Max web search results per query |
| `generator_strategy` | `select` | `standard`, `experimental`, `tot_bfs`, `tot_bfs_reverse`, `tot_bfs_bundled`, `tot_dfs`, `cot_topdown`, `cot_bottomup` | Criteria generation strategy |
| `search_mode` | `select` | `hybrid`, `cosine` | OpenSearch retrieval mode |
| `adjust_chunking` | `boolean` | — | Reveals `chunk_size` / `chunk_overlap` |
| `chunk_size` | numeric | 100–5000 | Max tokens per chunk (requires re-indexing) |
| `chunk_overlap` | numeric | 0–500 | Token overlap between chunks |
| `skip_rag` | `boolean` | — | Skip document retrieval, use only web search |
| `use_reranker` | `boolean` | — | Rerank retrieved chunks before gap analysis |
| `pdf_parser_strategy` | `select` | `docling`, `pypdf`, `llm` | PDF ingestion strategy |

Strategy-specific hyperparameters (shown via `show_when`):
- `adjust_tot` + `tot_*` (for `tot_bfs` / `tot_bfs_bundled`): `tot_n_handlungsfelder`, `tot_k_hf_candidates`, `tot_n_votes_hf`, `tot_k_kriterien`, `tot_n_kriterien_per_hf`, `tot_exploit_threshold`, `tot_explore_threshold`, `tot_k_ambition`, `tot_beam_width`, `tot_dependent_context`
- `adjust_rtot` + `rtot_*` (for `tot_bfs_reverse`): `rtot_k_kriterien_candidates`, `rtot_n_kriterien_per_set`, `rtot_n_votes_kriterien`, `rtot_k_ambition`, `rtot_k_hf_candidates`, `rtot_beam_width`, `rtot_hf_group_size`, `rtot_dependent_context`, `rtot_exploit_threshold`, `rtot_explore_threshold`
- `adjust_dfs` + `dfs_*` (for `tot_dfs`): `dfs_n_handlungsfelder`, `dfs_k_kriterien`, `dfs_n_per_hf`, `dfs_min_criteria_per_hf`, `dfs_max_hf_retries`, `dfs_k_ambition`, `dfs_lambda_es`, `dfs_lambda_ds`, `dfs_t_star`, `dfs_explore_band_width`, `dfs_es_percentile`

---

### 14. `GET /openrouter-models`

Fetch available models from the OpenRouter API.

**Response** (`application/json`):
- `200`:
  ```json
  {
    "models": [
      { "id": "string", "name": "string" }
    ]
  }
  ```
- `502`: `{ "detail": "Could not fetch OpenRouter models: ..." }`

---

### 15. `GET /health`

Simple health check.

**Response** (`application/json`):
```json
{ "status": "ok" }
```

---

## Dev Endpoints (`/dev`)

Defined in `dev_routes.py`. Local/debug only — not for production.

### `GET /dev/ping-embedder`

Send one test embedding request via OpenRouter.

**Response**:
```json
{
  "provider": "openrouter",
  "model": "string",
  "base_url": "https://openrouter.ai/api/v1/embeddings",
  "ok": true,
  "error": null,
  "error_type": null,
  "dimensions": 4096,
  "vector_preview": [0.0],
  "latency_ms": 120
}
```
`error_type` is `"timeout"`, `"network"`, `"embedding"` or the exception class name (then `traceback` is included).

### `POST /dev/inspect-pdf`

Parse a local PDF (must be inside the project directory) and return all chunks.

**Request Body**:

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `path` | `string` | Yes | — | Path to a PDF on the server |
| `strategy` | `string` | No | `PDF_PARSER_STRATEGY` | `docling` \| `pypdf` \| `llm` |
| `max_tokens` | `int` | No | `1000` | Max tokens per chunk (1–20000) |
| `overlap_tokens` | `int` | No | `100` | Overlap tokens (`0 ≤ overlap < max_tokens`) |

**Response**: `{file, parser, total_chunks, max_tokens, overlap_tokens, chunks: [{index, element_type, page_number, section_heading, is_standalone_table, token_count, text, metadata}]}`
- `403`: path outside project; `404`: file not found; `422`: invalid input

### `POST /dev/enrich-image-tables`

Re-run the vision LLM on image-table chunks, re-embed and update in place.

**Request Body** — `EnrichImageTablesRequest`:

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `indices` | `list[string]` | `["pdf_rag"]` | OpenSearch indices to scan |
| `docpath` | `string \| null` | `null` | Narrow to one PDF (`pdf_rag` only) |
| `dry_run` | `bool` | `false` | Describe tables without writing back |

**Response**: `{"updated": 0, "skipped": 0, "failed": 0, "details": [...]}`

---

## Global Error Response

Unhandled exceptions are logged and returned as:

```json
{ "detail": "Internal server error" }
```

**Status**: `500 Internal Server Error`
