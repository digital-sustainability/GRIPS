# RAG Verification Pipeline

Deterministic, multi-stage RAG + verification pipeline for Swiss sustainable public procurement compliance. Given a sector and a compliance question, the pipeline retrieves evidence, decides sufficiency, optionally web-searches, extracts and verifies factual claims, and generates structured procurement criteria (Handlungsfelder + Zuschlagskriterien with three ambition levels) as JSON.

Claude is invoked at tightly scoped decision points only — gap analysis, statement extraction, query optimization, per-claim LLM fallback, and final generation. All other orchestration is explicit Python control flow.

---

## Architecture

```
User query + sector + optional PDFs
        │
        ▼
[1] Parallel RAG Retrieval
    ├── OpenSearch pdf_rag index  (sector docs + user-uploaded PDFs)
    ├── Cross-sector docs         (sector_id produktuebergreifende_kriterien)
    └── Per-PDF queries           (one task per uploaded PDF)
        │ dedup + sort by hybrid score
        ▼
[2] Intelligence Gate (gap_analyzer.py)
    ├── threshold check → no-chunks check → LLM for borderline cases
    ├── sufficient? ──YES──▶ skip web search
    └── insufficient? ──NO──▶ [3] Web Search (Tavily via MCP)
        │                         └── results indexed to web_rag
        ▼
[4] Statement Extraction   (statement_extractor.py)
    Claude extracts StatementPair claims with source attribution
    + deterministic backfill matches chunk text to input chunks
        │
        ▼
[5] Verify with Retry Loop
    ├── Web lane:  ping → semantic → Claude Haiku LLM fallback
    ├── PDF lane:  semantic → Claude Haiku LLM fallback
    ├── verified ≥ MIN_VERIFIED_PAIRS? ──YES──▶ continue
    └── verified < MIN?  ──retry──▶ query_optimizer.py generates
                                     improved query → back to [1]
        │
        ▼
[6] Persist verified statements to run directory
        │
        ▼
[7] Generation (coordinator/generation/)
    Strategy selected by GENERATOR_STRATEGY env var or overrides.generator_strategy:
    ├── standard          — single LLM call, post-verification input
    ├── experimental      — pre-verification, raw chunks; post-generation
    │                       row verification via row_verifier.py
    ├── tot_bfs           — Tree-of-Thought beam search (BFS, dependent context)
    ├── tot_bfs_reverse   — Tree-of-Thought reverse BFS
    ├── tot_bfs_bundled   — Tree-of-Thought BFS with bundled generation
    ├── tot_dfs           — Tree-of-Thought DFS with adaptive thresholds
    ├── cot_topdown       — Chain-of-Thought top-down (HF → Kriterien)
    └── cot_bottomup      — Chain-of-Thought bottom-up (Kriterien → HF)
        │
        ▼
[8] Write generated.json to data/outputs/<run-id>/
```

---

## Pipeline components

| File | Role |
|------|------|
| `coordinator/pipeline.py` | Main async orchestrator |
| `coordinator/pipeline_stream.py` | SSE-streaming variant (standard strategy) |
| `coordinator/pipeline_stream_experimental.py` | SSE-streaming variant (experimental / ToT strategies) |
| `coordinator/gap_analyzer.py` | Sufficiency gate |
| `coordinator/statement_extractor.py` | Claim extraction with backfill |
| `coordinator/query_optimizer.py` | Retry query improvement |
| `coordinator/evaluation.py` | LLM-as-a-judge scoring — 5 row-level dimensions (1–5 scale, German), incl. grounding against source chunks |
| `coordinator/table_similarity.py` | Table-level diversity score (1–5; one LLM call across all generated rows) |
| `coordinator/row_verifier.py` | Post-generation grounding check (experimental pipeline) |
| `coordinator/generation/generator_base.py` | `BaseGenerator` ABC + strategy factory |
| `coordinator/generation/generator.py` | `StandardGenerator` |
| `coordinator/generation/generator_experimental.py` | `ExperimentalGenerator` |
| `coordinator/generation/generator_tot_bfs.py` | `TotBeamDependentContextBfsGenerator` |
| `coordinator/generation/generator_tot_reverse.py` | `ReverseTotBfsGenerator` |
| `coordinator/generation/generator_tot_bfs_bundled_generation.py` | `TotBfsBundledGenerator` |
| `coordinator/generation/generator_tot_dfs.py` | `TotDfsGenerator` (DFS with DPTS-style adaptive thresholds) |
| `coordinator/generation/generator_cot_topdown.py` | `CotTopDownGenerator` (HF → Kriterien reasoning) |
| `coordinator/generation/generator_cot_bottomup.py` | `CotBottomUpGenerator` (Kriterien → HF reasoning) |
| `coordinator/generation/generator_tot_common.py` | Shared helpers (fact-store, source injection, LLM dispatch) for ToT generators |
| `mcp_servers/server.py` | Unified FastMCP server |
| `shared/schemas.py` | All Pydantic models |
| `shared/llm_client.py` | Provider-agnostic LLM client |
| `shared/run_config.py` | Per-run ContextVar config resolution |
| `shared/opensearch_utils.py` | OpenSearch client, index lifecycle, hybrid pipeline |
| `shared/pdf_parsers/` | PDF parser implementations: `base.py` (ABC + `DocElement`), `docling_parser.py`, `pypdf_parser.py`, `llm_parser.py` |
| `shared/docling_parser.py` | Backward-compatibility shim — re-exports from `shared/pdf_parsers/` |
| `shared/chunker.py` | Tiktoken-based text chunker (fallback for pypdf path) |
| `shared/reranker.py` | Optional Cohere reranking via OpenRouter |
| `shared/embedder.py` | OpenRouter embedding client |
| `shared/image_table_enricher.py` | Post-indexing vision LLM enrichment for image-table chunks |
| `shared/tot_html_viz.py` | Standalone HTML tree visualisations for ToT-BFS generators |
| `formatter/excel_formatter.py` | Export pipeline output to Excel (not currently called by the pipeline) |
| `formatter/schema_validator.py` | Validate generated JSON against expected schema (not currently called by the pipeline) |
| `config.py` | All defaults and environment config |

---

## Generator strategies

Select via `GENERATOR_STRATEGY` env var or per-run `overrides`:

| Strategy | Description |
|----------|-------------|
| `standard` (default) | Single LLM call after verification; most predictable |
| `experimental` | Generates from raw chunks without pre-verification; each generated row is then verified for grounding by `row_verifier.py` |
| `tot_bfs` | Tree-of-Thought beam search — generates candidate criteria in parallel beams and selects the best path |
| `tot_bfs_reverse` | Reverse ToT BFS — generates criteria first, then ambition levels, then clusters criteria into Handlungsfelder |
| `tot_bfs_bundled` | Tree-of-Thought BFS with LLM calls bundled per Handlungsfeld (lower LLM call count) |
| `tot_dfs` | Tree-of-Thought DFS — Handlungsfelder processed sequentially with adaptive early-stop / deep-seek thresholds |
| `cot_topdown` | Chain-of-Thought top-down — reasons from Handlungsfelder down to Kriterien |
| `cot_bottomup` | Chain-of-Thought bottom-up — reasons from Kriterien up to Handlungsfelder |

All strategies except `standard` (i.e. `experimental`, ToT and CoT) use `run_pipeline_stream_experimental` and are routed automatically based on the `generator_strategy` override in `/run-pipeline-stream`.

---

## OpenSearch indices

| Index | Config key | Purpose |
|-------|-----------|---------|
| `pdf_rag` | `OPENSEARCH_PDF_INDEX` | Sector docs + user-uploaded PDFs — hybrid BM25+kNN with embeddings |
| `web_rag` | `OPENSEARCH_WEB_INDEX` | Tavily results — pure key-value, no embeddings; keyed by `analysis_id`; chunk_id is `SHA-256(url + content[:64])[:12]` |

Cross-sector documents (sector_id `produktuebergreifende_kriterien` in `pdf_rag`) are always queried alongside the requested sector, contributing up to `CROSS_SECTOR_TOP_K` chunks.

---

## MCP tools

FastMCP over streamable HTTP on `MCP_PORT` (default: 8005):

| Tool | Purpose |
|------|---------|
| `websearch_raw` | Tavily raw results (indexed to `web_rag`) |
| `websearch_with_synthesis` | Tavily + LLM synthesis (`COORDINATOR_MODEL`) |
| `index_pdf` | Index a single user-uploaded PDF |
| `query_sector_rag` | Query all indexed PDFs belonging to a sector |
| `query_pdf_rag` | Query a specific indexed PDF |
| `verify_statement_pairs` | Batch verification router |

---

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/run-pipeline` | Run full pipeline, return `PipelineOutput` |
| `POST` | `/run-pipeline-stream` | Stream pipeline progress as SSE |
| `POST` | `/run-evaluation` | LLM-as-a-judge: 5 row-level dimensions + table-level diversity score. Response: `{"evaluation_result": [...], "table_similarity": {...} \| null}` |
| `POST` | `/upload-document` | Save uploaded PDF, return absolute path |
| `POST` | `/upload-sector-document` | Save a PDF into a sector-specific folder and optionally ingest into OpenSearch |
| `POST` | `/cleanup-documents` | Delete uploaded PDFs + OpenSearch entries |
| `POST` | `/cleanup-web-chunks` | Delete all web search chunks for a given `analysis_id` from `web_rag` |
| `POST` | `/clean-output` | Strip internal chunk references from output rows |
| `GET` | `/download/{filename}` | Download a file from `data/outputs/` (served as Excel) |
| `GET` | `/chunks/{id}` | Chunk metadata (bbox, page, source) |
| `GET` | `/chunks/{id}/pdf` | Stream source PDF |
| `GET` | `/chunks/{id}/image` | Serve table screenshot PNG |
| `GET` | `/health` | Health check |
| `GET` | `/config-schema` | User-configurable pipeline parameters |
| `GET` | `/openrouter-models` | Available OpenRouter models |

Dev-only endpoints (mounted under `/dev`):

| Endpoint | Purpose |
|----------|---------|
| `GET /dev/ping-embedder` | Test embedding connectivity + latency |
| `POST /dev/inspect-pdf` | Parse a local PDF with Docling and return all chunks |
| `POST /dev/enrich-image-tables` | Re-run vision LLM on image-table chunks in any index |

---

## Running locally

For the web application and pipeline together, follow the [repository quick start](../README.md). To run the pipeline by itself, create a Python 3.11 environment and install `requirements.lock`.

Requires:
- `OPENROUTER_API_KEY` (all LLM and embedding calls go through OpenRouter) and `TAVILY_API_KEY` in `.env`
- OpenSearch reachable at `OPENSEARCH_HOST:OPENSEARCH_PORT` (default `localhost:9200`), e.g. `docker compose up -d opensearch`
- MCP server started before FastAPI (start the MCP process before submitting a pipeline request)

```bash
# Terminal 1 — MCP server
python start_servers.py

# Terminal 2 — FastAPI coordinator
uvicorn main:app --reload --port 8000

# Terminal 3 — quick test run
python run.py
```

Manual API call:

```bash
curl -X POST http://localhost:8000/run-pipeline \
  -H "Content-Type: application/json" \
  -d '{"prompt": "...", "analysis_id": 1, "doclist": [], "sector": "ernaehrung"}'
```

`analysis_id` (int) is required by `PipelineRequest`. See `API_ENDPOINTS.md` for all fields.

The shell scripts in `scripts/` are outdated: `start_servers.sh` launches per-module MCP servers that no longer exist, and `open_terminals.sh` uses hard-coded local paths. Use `start_servers.py` instead.

---

## Docker

Starts FastAPI, MCP, OpenSearch, and Phoenix together:

```bash
docker compose up -d
```

See `DOCKER.md` for full deployment details.

---

## Configuration

All defaults in `config.py`. Only parameters read via `os.getenv` can be overridden by environment variables (marked **env** below); the rest are module constants edited in `config.py`. Per-run overrides via `PipelineRequest.overrides` dict for keys listed in `shared/configurable_params.py` (ContextVar-safe across concurrent runs).

Key parameters:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `OPENROUTER_API_KEY` (env) | — | All LLM and embedding calls (OpenRouter via OpenAI SDK) |
| `TAVILY_API_KEY` (env) | — | Web search |
| `COORDINATOR_MODEL` (env) | `anthropic/claude-sonnet-4-5` | Extraction, gap analysis, web synthesis, generation |
| `CHECKER_MODEL` (env) | `anthropic/claude-haiku-4-5` | Per-claim LLM verification |
| `EVALUATION_MODEL` (env) | `anthropic/claude-haiku-4-5` | LLM-as-a-judge scoring |
| `EMBEDDING_MODEL` (env) | `qwen/qwen3-embedding-8b` | OpenRouter embedding model |
| `EMBEDDING_DIMENSIONS` (env) | `4096` | Must match OpenSearch knn_vector dimension |
| `OPENSEARCH_HOST` / `OPENSEARCH_PORT` (env) | `localhost` / `9200` | OpenSearch connection |
| `OPENSEARCH_SEARCH_MODE` (env) | `hybrid` | `hybrid` (BM25+kNN RRF) or `cosine` (pure kNN) |
| `MCP_HOST` (env) | `localhost` | Host the coordinator uses to reach the MCP server (`MCP_PORT=8005`) |
| `PDF_PARSER_STRATEGY` (env) | `docling` | `docling` / `pypdf` / `llm` |
| `GAP_THRESHOLD` | `0.75` | Cosine similarity below this triggers web search (cosine mode) |
| `HYBRID_GAP_THRESHOLD` | `0.2` | RRF/hybrid score below this triggers web search (hybrid mode) |
| `SEMANTIC_SIMILARITY_THRESHOLD` | `0.55` | SemanticChecker min cosine |
| `PDF_CHUNK_SIMILARITY_THRESHOLD` | `0.60` | PDF statement checker min cosine |
| `RAG_TOP_K` | `25` | Chunks fetched per RAG source |
| `CROSS_SECTOR_TOP_K` | `10` | Cross-sector chunks included per query |
| `MAX_RETRIES` | `1` | Max retry rounds with optimized query |
| `MIN_VERIFIED_PAIRS` | `1` | Minimum verified pairs required before accepting result |
| `GENERATOR_STRATEGY` (env) | `standard` | `standard` / `experimental` / `tot_bfs` / `tot_bfs_reverse` / `tot_bfs_bundled` / `tot_dfs` / `cot_topdown` / `cot_bottomup` |
| `USE_RERANKER` | `false` | Enable Cohere reranking via OpenRouter after retrieval |
| `RERANKER_MODEL` (env) | `cohere/rerank-4-pro` | Reranker model |
| `CHUNK_SIZE` | `1000` | Max tokens per chunk (tiktoken cl100k_base) |
| `CHUNK_OVERLAP` | `100` | Overlap tokens between chunks |
| `VISION_MODEL` (env) | `anthropic/claude-haiku-4.5` | Vision LLM used to describe image-table chunks |
| `EMBED_IMAGE_TABLES` (env) | `true` | Whether to call the vision LLM for image-table enrichment |
| `MAX_STATEMENT_PAIRS` | `15` | Cap on extracted statement pairs per run |
| `TAVILY_MAX_RESULTS` | `8` | Max results fetched from Tavily web search |
| `QUERY_MAX_CHARS` | `200` | Max length for optimized web search queries |
| `QUERY_OPTIMIZER_MAX_ATTEMPTS` | `3` | Max retry rounds for query optimizer |
| `CHECKER_VERIFY_CONCURRENCY` | `16` | Max concurrent statement verifications |
| `EVALUATION_CONCURRENCY` | `5` | Max concurrent evaluation LLM calls |
| `ROW_VERIFY_CONCURRENCY` | `8` | Max concurrent row verifications (experimental pipeline) |
| `LLM_CHECKER_MAX_CHARS` | `5000` | Truncation for source text passed to LLM checker / evaluation grounding |
| `PHOENIX_ENABLED` (env) | `true` | Enable OTel tracing to `PHOENIX_ENDPOINT` (`http://localhost:6006/v1/traces`) |

To add a user-facing configurable parameter, append a descriptor to `CONFIGURABLE_PARAMS` in `shared/configurable_params.py` and call `resolve("key", DEFAULT)` at the usage site. The `/config-schema` endpoint exposes these automatically.

---

## Observability

- Phoenix/Arize traces at `http://localhost:6006` when `PHOENIX_ENABLED=true`
- Token usage written to `data/token_usage.json`
- `@traced` decorator in `shared/tracing.py` for custom spans
- httpx auto-instrumentation propagates trace context so coordinator + MCP spans join one trace

---

## Testing

No automated test suite. Manual flow:

1. Start MCP + FastAPI, run `python run.py`
2. Confirm output files appear under `data/outputs/<run-id>/`
3. Inspect terminal logs for verification counts
4. Review Phoenix traces at `http://localhost:6006`

---

## CI / Automation

Two weekly GitHub Actions workflows run on Sundays (both can also be triggered manually via `workflow_dispatch`):

| Workflow | Schedule | What it does |
|----------|----------|--------------|
| `update_readme.yml` | Sun 22:45 UTC | Reviews today's commits and updates `README.md` (and `CLAUDE.md` if needed), then opens a PR |
| `nightly-refactor.yml` | Sun 01:05 UTC | Reviews today's commits for clean-code issues (naming, duplication, readability) and opens a PR with improvements — no business-logic changes |

Both use `claude-code-action` with an OAuth token and require `CLAUDE_CODE_OAUTH_SECRET` in repository secrets.

---

## Further reading

- `PIPELINE.md` — technical deep-dive into each step
- `API_ENDPOINTS.md` — full REST spec
- `DOCKER.md` — deployment guide
- `mcp_servers/MCP_TOOLS.md` — MCP tool reference
- `docs/` — flowcharts and additional notes
