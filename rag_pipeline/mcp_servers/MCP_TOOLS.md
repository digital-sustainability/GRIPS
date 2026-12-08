# MCP Server — Tools Documentation

All tools are defined in `mcp_servers/server.py` using the `@mcp.tool()` decorator (FastMCP, streamable HTTP on `MCP_PORT=8005`).
Helper modules under `websearch/`, `web_rag/`, `pdf_rag/`, and `checker/` contain the implementation logic.

---

## Web Search

Both web search tools index their output into the `web_rag` OpenSearch index (`mcp_servers/web_rag/indexer.py`) so that downstream steps can resolve sources by `chunk_id`. `web_rag` is a plain key-value index (no embeddings); `chunk_id = SHA-256(url + content[:64])[:12]` and is used as the document `_id` (natural upsert). Documents are tagged with `analysis_id` so they can be removed later via `POST /cleanup-web-chunks`.

### `websearch_raw`

Performs a raw Tavily web search (no LLM synthesis) and indexes every result into `web_rag`.

**Input Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `query` | `string` | Yes | — | Search query to execute |
| `analysis_id` | `int` | Yes | — | Analysis lifecycle ID stored on each indexed web chunk |
| `max_results` | `int` | No | `TAVILY_MAX_RESULTS` (`8`) | Maximum number of results to return |
| `search_depth` | `string` | No | `"basic"` | `"basic"` or `"advanced"` |
| `include_domains` | `list[string] \| null` | No | `null` | Domains to restrict results to |
| `exclude_domains` | `list[string] \| null` | No | `null` | Domains to exclude from results |

**Returns** (`WebSearchRawResponse`):

```json
{
  "query": "string",
  "results": [
    {
      "title": "string",
      "url": "string",
      "content": "string",
      "score": 0.92,
      "chunk_id": "a1b2c3d4e5f6"
    }
  ]
}
```

---

### `websearch_with_synthesis`

Executes a Tavily web search and uses `COORDINATOR_MODEL` (via OpenRouter) to synthesize a grounded answer with citations. The synthesized answer is indexed into `web_rag` as a single chunk (title `"Synthesized answer"`, url = first source). If the LLM call or JSON parsing fails, falls back to Tavily's own answer plus the raw source list.

**Input Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `query` | `string` | Yes | — | Search query to execute |
| `analysis_id` | `int` | Yes | — | Analysis lifecycle ID stored on the indexed chunk |
| `max_results` | `int` | No | `50` | Maximum number of Tavily results |
| `search_depth` | `string` | No | `"advanced"` | `"basic"` or `"advanced"` |
| `system_prompt` | `string` | No | `""` | Custom system prompt (empty → built-in German prompt) |
| `include_domains` | `list[string] \| null` | No | `null` | Domains to restrict results to |
| `exclude_domains` | `list[string] \| null` | No | `null` | Domains to exclude from results |

**Returns** (`WebSearchSynthesisResponse`):

```json
{
  "answer": "string",
  "sources": [
    { "title": "string", "url": "string" }
  ],
  "chunk_id": "a1b2c3d4e5f6"
}
```

---

## PDF RAG

All PDFs (user uploads and sector documents) share the single `pdf_rag` OpenSearch index, distinguished by the `docpath` keyword field (repo-root-relative path). See `docs/DOCLING_OPENSEARCH.md` for parsing, embedding, and index details.

### `index_pdf`

Parses a single PDF with the configured parser (`PDF_PARSER_STRATEGY`), embeds the chunks, and bulk-indexes them into `pdf_rag`.

**Input Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `docpath` | `string` | Yes | — | Path to the PDF (raises `FileNotFoundError` if missing) |

**Returns**:

```json
{
  "chunks_indexed": 47,
  "docpath": "string"
}
```

**Notes:** Skips re-indexing (returns the existing chunk count) if the PDF already has documents in `pdf_rag` and the index's embedding stamp matches the current config. If the stamp differs, that PDF's documents are deleted and re-indexed.

---

### `query_sector_rag`

Hybrid (or cosine) search across all indexed PDFs belonging to a sector, i.e. documents whose `docpath` starts with `data/sector_documents/{sector_id}/`.

**Input Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `query` | `string` | Yes | — | Query text to search for |
| `topk` | `int` | No | `5` | Number of top results to return |
| `sector_id` | `string` | No | `""` | Sector folder name (e.g. `ernaehrung`, `bau_hochbau`); must match `[A-Za-z0-9_-]+`. Returns empty if omitted |
| `search_mode` | `string` | No | `OPENSEARCH_SEARCH_MODE` (`"hybrid"`) | `"hybrid"` (BM25 + kNN via search pipeline) or `"cosine"` (pure kNN) |

**Returns** (`RagResult`): same shape as `query_pdf_rag`. Returns empty if the `pdf_rag` index does not exist yet (no auto-indexing).

---

### `query_pdf_rag`

Retrieves the top-k most relevant chunks from a specific indexed PDF. Triggers indexing automatically if the index does not exist, the PDF has no documents yet, or the embedding stamp changed.

**Input Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `query` | `string` | Yes | — | Query text to search for |
| `topk` | `int` | No | `5` | Number of top results to return |
| `docpath` | `string` | No | `""` | Path to the PDF; returns empty if omitted |
| `search_mode` | `string` | No | `OPENSEARCH_SEARCH_MODE` (`"hybrid"`) | `"hybrid"` or `"cosine"` |

**Returns** (`RagResult`):

```json
{
  "chunks": [
    {
      "chunk": "string",
      "chunk_id": "string",
      "score": 0.91,
      "source_type": "pdf",
      "source_path": "string",
      "page_number": 3,
      "section_heading": "string",
      "element_type": "text",
      "is_image_table": false,
      "metadata": {},
      "cleaned_text": "string"
    }
  ]
}
```

Further `RagChunk` fields (`chunk_position`, `is_neighbor`, `neighbor_of`) exist in `shared/schemas.py` but are not populated by these tools.

---

## Checker

### `verify_statement_pairs`

Verifies a batch of statement-source pairs concurrently (`CHECKER_VERIFY_CONCURRENCY=16`). Routes each pair through a checker chain depending on `source_type` (`mcp_servers/checker/verifier.py`):

- **Web sources** (`source_type="web"`): resolve `chunk_id` → URL via `web_rag` → Ping → Semantic (`SEMANTIC_SIMILARITY_THRESHOLD`) → LLM (`CHECKER_MODEL`)
- **PDF / internal sources**: PDF semantic check of statement vs. `chunk_text` (`PDF_CHUNK_SIMILARITY_THRESHOLD`) → LLM (`CHECKER_MODEL`)

Pairs whose LLM response fails to parse (`LLMParsingError`) are retried once; if the retry also fails they are rejected with reason `"LLM parsing failed after retry"`. Any other exception rejects the pair with a `"Verification error: ..."` reason.

**Input Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `pairs` | `list[dict]` | Yes | — | List of `StatementPair` objects to verify |
| `overrides` | `dict \| null` | No | `null` | Run-scoped config overrides from the coordinator (applied via `set_overrides`, e.g. `checker_model`, thresholds) |

Each `StatementPair` dict:

| Field | Type | Description |
|-------|------|-------------|
| `pair_id` | `string` | Short ID (defaults to first 8 chars of a UUID) |
| `statement` | `string` | Claim to verify |
| `source_type` | `"pdf" \| "internal" \| "web"` | Selects the verification lane |
| `chunk_id` | `string \| null` | Stable chunk identity (`web_rag` / `pdf_rag`); required for web pairs |
| `chunk_text` | `string \| null` | Source chunk text (pdf/internal lane) |
| `source_path` | `string \| null` | Source file path (pdf/internal only) |

**Returns**:

```json
{
  "verified": [
    {
      "pair_id": "string",
      "statement": "string",
      "url": "string | null",
      "source_path": "string | null",
      "chunk_id": "string | null",
      "statement_true": true,
      "confidence": 0.95,
      "reason": null
    }
  ],
  "rejected": [
    {
      "pair_id": "string",
      "statement": "string",
      "url": "string | null",
      "source_path": "string | null",
      "chunk_id": "string | null",
      "statement_true": false,
      "confidence": null,
      "reason": "string"
    }
  ]
}
```

`url` is only set for web pairs (resolved from `web_rag` for display).

---

## Coordinator Tasks

These are not MCP tools — they are internal Python functions called by the coordinator during pipeline execution. All LLM calls use `coordinator_model` (configurable via `overrides`).

---

### `extract_statement_pairs` — `coordinator/statement_extractor.py`

Takes the merged retrieval context (RAG chunks + web search results) and uses an LLM to extract factual statement-source pairs that directly answer the user query.

**Input:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `prompt` | `str` | Original user query |
| `chunks` | `list[RagChunk]` | Chunks from sector/PDF RAG retrieval |
| `web_raw` | `WebSearchRawResponse \| None` | Raw Tavily search results (optional) |
| `web_synthesis` | `WebSearchSynthesisResponse \| None` | Synthesized web answer (optional; used only if it carries a `chunk_id`) |

**Returns:** `list[StatementPair]`

Each `StatementPair`:

| Field | Type | Description |
|-------|------|-------------|
| `statement` | `str` | Extracted factual claim |
| `source_type` | `"web" \| "pdf" \| "internal"` | Origin of the claim |
| `chunk_id` | `str \| null` | Chunk the claim was taken from (emitted by the LLM) |
| `chunk_text` | `str \| null` | Full text of the referenced chunk (resolved deterministically) |
| `source_path` | `str \| null` | File path of the source document (pdf/internal only) |

**What it does:**
1. Builds a context string from all input sources, each tagged with `[SOURCE type=... path=... chunk_id=...]` (web: `[SOURCE type=web chunk_id=... url=... title=...]`)
2. Sends a single LLM call with a strict German-language system prompt instructing it to only extract claims explicitly present in the context (max `max_statement_pairs`, default `MAX_STATEMENT_PAIRS=15`)
3. Parses the returned JSON array into `StatementPair` objects (`statement`, `source_type`, `chunk_id`); an empty array raises `LLMParsingError`
4. Runs `_resolve_chunk_references`: fills `chunk_text` / `source_path` from the chunk ID — pdf/internal from the in-memory retrieved chunks, web from the `web_rag` index — so the LLM never has to copy source text or paths

---

### `analyze_gap` — `coordinator/gap_analyzer.py`

Decides whether the retrieved chunks are sufficient to answer the query, or whether a web search is needed. Uses a hybrid strategy to avoid unnecessary LLM calls.

**Input:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `merged` | `MergedRagResult` | Merged RAG results including average retrieval score |
| `original_prompt` | `str` | The user's original query |

**Returns:** `GapAnalysis`

| Field | Type | Description |
|-------|------|-------------|
| `sufficient` | `bool` | Whether retrieved context is enough |
| `avg_similarity` | `float` | Average score of retrieved chunks (cosine similarity or hybrid score, depending on search mode) |
| `reason` | `str` | Explanation of the decision |

**What it does** (three-path strategy):
1. **No chunks** → immediately returns `sufficient=False`
2. **avg similarity ≥ `gap_threshold`** → immediately returns `sufficient=True` (no LLM call). Default threshold is `HYBRID_GAP_THRESHOLD=0.2` in hybrid mode, `GAP_THRESHOLD=0.75` in cosine mode; overridable via `gap_threshold`
3. **Borderline** (below threshold but chunks exist) → asks Claude for a binary `{"sufficient": true|false, "reason": "..."}` decision; defaults to `sufficient=False` on any parse error

---

### `optimize_query` — `coordinator/query_optimizer.py`

Generates a refined, targeted web search query for retry rounds. Receives the original prompt and the list of sources that failed in the previous round, so it can produce a meaningfully different query.

**Input:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `original_prompt` | `str` | The user's original question |
| `failed_sources` | `list[FailedSource]` | Sources that failed in the previous round (url + reason per entry) |
| `retry_count` | `int` | Current retry number (1-indexed) |

**Returns:** `str` — a single optimised search query (≤ `QUERY_MAX_CHARS` characters)

**What it does:**
1. Builds a prompt listing all previously failed sources with their failure reasons
2. Asks Claude to generate one precise search query targeting regulatory databases, official EU publications, or recognised standards bodies
3. Enforces the character limit with up to `QUERY_OPTIMIZER_MAX_ATTEMPTS=3` attempts; if all exceed the limit, returns the shortest generated query truncated to the limit
4. Falls back to the (truncated) original prompt if all attempts fail entirely

---

### `generate_json` — `coordinator/generation/generator.py`

Used by the `standard` generator strategy (`StandardGenerator`). Other strategies are selected via `get_generator()` in `coordinator/generation/generator_base.py`.

Transforms verified statement-source pairs into a structured JSON table of `Handlungsfelder` (action areas) and `Zuschlagskriterien` (award criteria) for Swiss public procurement.

**Input:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `prompt` | `str` | Original user query / sector label |
| `verified` | `list[VerificationResult]` | Verified statement-source pairs (only `statement_true=True` are used) |
| `run_dir` | `Path \| None` | If provided, the full LLM prompt is persisted as `generator_prompt.txt` |

**Returns:** `str` — JSON string of the filtered, sourced procurement criteria table

**What it does:**
1. Builds a user message listing all verified facts as numbered `[FAKT N]` entries with confidence scores and source references
2. Makes a single LLM call with a detailed German-language system prompt instructing it to generate a structured procurement criteria JSON (fields: `handlungsfeldId`, `handlungsfeld`, `kriteriumId`, `kategorieKriterium`, `ausschreibungskriterium`, `ambitionsniveauBasis`, `ambitionsniveauGutePraxis`, `ambitionsniveauVorbild`, `fact_ids`)
3. **`_inject_sources`**: replaces LLM-authored `fact_ids` with deterministic `quelle` (verified source URLs/paths) and `chunk_ids` fields
4. **`_filter_unsourced_rows`**: discards any rows whose `quelle` does not match a known verified source, ensuring every output row is traceable

Output row structure:

| Field | Type | Description |
|-------|------|-------------|
| `handlungsfeldId` | `str` | Action area ID (sequential) |
| `handlungsfeld` | `str` | One-sentence description of the action area |
| `kriteriumId` | `str` | Criterion ID (sequential) |
| `kategorieKriterium` | `str` | Criterion type: `TS`, `ZK`, `EK`, or `TB` |
| `ausschreibungskriterium` | `str` | Multi-sentence criterion description with evidence methods |
| `ambitionsniveauBasis` | `str` | Baseline ambition level (with quantitative targets where possible) |
| `ambitionsniveauGutePraxis` | `str` | Good-practice ambition level |
| `ambitionsniveauVorbild` | `str` | Best-in-class ambition level |
| `quelle` | `str` | Pipe-separated list of verified source URLs/paths |
| `chunk_ids` | `list[str]` | Chunk IDs of the verified facts the row cites |

---

## Summary

| Tool | Module | Description |
|------|--------|-------------|
| `websearch_raw` | websearch + web_rag | Raw Tavily search, results indexed into `web_rag` |
| `websearch_with_synthesis` | websearch + web_rag | Tavily search + LLM-synthesized answer, indexed into `web_rag` |
| `index_pdf` | pdf_rag | Index a single PDF into `pdf_rag` |
| `query_sector_rag` | pdf_rag | Hybrid search over all PDFs of a sector |
| `query_pdf_rag` | pdf_rag | Hybrid search over a specific PDF (auto-indexes) |
| `verify_statement_pairs` | checker | Verify claims against their sources |
| `extract_statement_pairs` | coordinator | Extract factual claims from retrieval context |
| `analyze_gap` | coordinator | Decide if RAG context is sufficient or web search is needed |
| `optimize_query` | coordinator | Generate a refined web search query for retry rounds |
| `generate_json` | coordinator | Generate structured procurement criteria table from verified facts (standard strategy) |
