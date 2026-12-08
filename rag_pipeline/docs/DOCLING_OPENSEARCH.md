# Docling + OpenSearch RAG Pipeline

How PDFs are parsed, chunked, embedded, indexed, and retrieved.

---

## Overview

Two indices live in OpenSearch:

| Index | Config key | Purpose | Filter field |
|-------|-----------|---------|-------------|
| `pdf_rag` | `OPENSEARCH_PDF_INDEX` | All PDFs — sector documents (`data/sector_documents/<sector_id>/…`) and user uploads — hybrid BM25 + kNN | `docpath` keyword (term for one PDF, prefix for a sector) |
| `web_rag` | `OPENSEARCH_WEB_INDEX` | Tavily results — key-value only, no embeddings, keyed by `chunk_id`, tagged with `analysis_id` | `analysis_id` keyword |

Only `pdf_rag` is searched with the **hybrid BM25 + kNN** pipeline (RRF, with a min-max fallback). `web_rag` is only read by `chunk_id` lookups (`mcp_servers/web_rag/indexer.py`). The rest of this document covers `pdf_rag`.

---

## 1. PDF Parsing & Chunking

The parser is chosen by `get_parser()` in `shared/pdf_parsers/base.py`: explicit argument → per-run override `pdf_parser_strategy` → `PDF_PARSER_STRATEGY` (default `docling`). All parsers implement `PDFParser.parse(path, max_tokens, overlap_tokens, min_tokens) -> list[DocElement]`.

| Strategy | Class | What it does |
|----------|-------|-------------|
| `docling` (default) | `DoclingParser` (`shared/pdf_parsers/docling_parser.py`) | Structure-aware Docling parsing + table extraction; falls back to pypdf + tiktoken on any exception |
| `pypdf` | `PyPDFParser` (`shared/pdf_parsers/pypdf_parser.py`) | `page.extract_text()` per page → `chunk_text()`; no ML models |
| `llm` | `LLMParser` (`shared/pdf_parsers/llm_parser.py`) | Sends the whole PDF (base64, OpenRouter `file` content block) to `PDF_PARSER_LLM_MODEL` for verbatim OCR-style Markdown transcription (tables as HTML), then `chunk_text()`; warns above 20 MB. Elements carry `metadata.parser="llm"` and no page numbers |

`shared/docling_parser.py` is a backward-compatibility shim that re-exports `DocElement`, `deep_clean`, and `parse_pdf_to_chunks()` (a thin wrapper around `DoclingParser().parse`).

### `DocElement` (`shared/pdf_parsers/base.py`)

| Field | Description |
|-------|-------------|
| `text` | Raw chunk text (Markdown for tables) |
| `element_type` | `text` \| `table` \| `list_item` \| `footnote` \| `caption` \| `heading` \| `picture` \| `formula` \| `code` |
| `page_number`, `section_heading` | Provenance |
| `is_standalone_table` | Table extracted as its own element |
| `is_image_table` | Complex table also saved as PNG (`metadata.image_path`) |
| `metadata` | e.g. `bbox` (normalised page coords), `table_page`, `table_idx`, `image_path` |
| `cleaned_text` | `deep_clean(text)` — HTML unescaped, tags and Markdown table syntax stripped, whitespace collapsed; used for embeddings and display |

### Docling path

```
PDF file
   │
   ▼
┌──────────────────────────────────────────────────────────────┐
│  DocumentConverter  (Docling, cached per process)            │
│  • do_ocr = False                                            │
│  • do_table_structure = True                                 │
│  • generate_page_images = True                               │
│  • accelerator: mps | cuda | cpu (auto-detected)             │
└──────────────────────┬───────────────────────────────────────┘
                       │  DoclingDocument
                       ▼
         ┌──────────────────────────────────────────┐
         │  HybridChunker (merge_peers=True)        │
         │  tokenizer = OpenAITokenizer(            │
         │     tiktoken TOKENIZER_ENCODING,         │
         │     max_tokens = chunk_size)             │
         │  structure-aware + token-bounded         │
         └──────────┬───────────────────────────────┘
                    │  chunks
                    ▼
          Text DocElements
          • element_type  from first non-heading doc_item label
          • page_number   first doc_item with provenance
          • section_heading  last entry of chunk.meta.headings
          • metadata.bbox    merged bbox on the anchor page
```

`overlap_tokens` is not used by `HybridChunker`; it only applies to the `chunk_text()` paths (pypdf fallback, `pypdf`, `llm`).

**Table extraction (second pass over `doc.iterate_items()`):**

```
DoclingDocument
   │
   ├── SECTION_HEADER / TITLE → update current_heading tracker
   │
   └── TABLE items
          │
          ├── complex? (>30 cells, or any row/col span > 1)
          │      YES → save PNG to data/table_images/<stem>_table_<idx>.png
          │            text = export_to_markdown() (or "[Complex table on page N]")
          │            DocElement(element_type="table",
          │                       is_standalone_table=True, is_image_table=True,
          │                       metadata={table_page, table_idx, image_path, bbox})
          │
          └──    NO  → text = export_to_markdown()
                       (fallback: str(item.data) → item.text; empty → skipped)
                       DocElement(element_type="table", is_standalone_table=True,
                                  metadata={table_page, table_idx, bbox})
```

Finally, elements with fewer than `min_tokens` (`MIN_TOKENS_PER_CHUNK=20`) tiktoken tokens are dropped (same filter in the pypdf and llm parsers).

**Result:** a Docling-parsed PDF produces text chunks (tables can also appear inline in their section's chunk) plus standalone table chunks.

**Fallback path** (if Docling raises any exception):

```
pypdf PdfReader
   │  page.extract_text()  per page
   ▼
chunk_text()  →  list[DocElement(element_type="text", page_number=…)]
```

### `chunk_text()` (`shared/chunker.py`)

Splits on sentence boundaries (`(?<=[.!?])\s+`), accumulates tiktoken tokens up to `max_tokens`, and starts each new chunk with the last `overlap_tokens` tokens of the previous one. Sentences longer than `max_tokens` are hard-split with stride `max_tokens - overlap_tokens`. Chunks with ≤ `MIN_CHUNK_CHARS` (50) non-whitespace-stripped characters are discarded.

---

## 2. Image-Table Enrichment

Complex tables render poorly as Markdown, so their text is replaced by a vision-LLM description:

- **At index time** (`_enrich_image_table_docs` in `mcp_servers/pdf_rag/indexer.py`): if `EMBED_IMAGE_TABLES=true`, every doc with `is_image_table` and an `image_path` is described in parallel via `describe_table_image_async()` (`VISION_MODEL`, `VISION_MAX_TOKENS`). On success `text` is replaced; on failure the Markdown stays.
- **After the fact** (`shared/image_table_enricher.enrich_index`, exposed as `POST /dev/enrich-image-tables`): scans an index for `is_image_table=true` (up to 500 hits, optional `docpath` filter for `pdf_rag`), describes each image, re-embeds, and updates `text` + `embedding` in place. Supports `dry_run`.

---

## 3. Embedding

```
list[doc]
   │
   │  build_embed_text(doc)       ← shared/embedder.py
   │    base = cleaned_text or text
   │    if EMBED_HEADING_PREFIX: prepend "Table:" (tables) and section_heading
   ▼
embed_documents(texts)
   │
   │  Provider: OpenRouter  (POST https://openrouter.ai/api/v1/embeddings)
   │  Model:    EMBEDDING_MODEL  (default qwen/qwen3-embedding-0.6b)
   │  Batches of 32, 60 s timeout per batch
   ▼
list[list[float]]  (one EMBEDDING_DIMENSIONS-dim vector per chunk)
```

The stored `text` field is left unchanged, so BM25 always matches on the raw text. Queries are embedded with `embed_query()` (same endpoint, no prefix). `warm_up()` is a no-op for OpenRouter.

---

## 4. Indexing into OpenSearch

```
list[{text, cleaned_text, docpath, source, sector_id, page_number,
      section_heading, element_type, is_image_table, metadata}]
   │
   │  + embedding, + chunk_id (uuid4 hex[:12])
   │  _id = pdf_<sha256(docpath)[:16]>_<i>
   ▼
opensearchpy.helpers.bulk()    (chunk_size=500, request_timeout=120)
   │
   ▼
┌──────────────────────────────────────────────────────────────┐
│  OpenSearch index  pdf_rag                                   │
│                                                              │
│  Index settings:                                             │
│    knn = true                                                │
│    knn.algo_param.ef_search = 100                            │
│    shards = 1,  replicas = 0                                 │
│                                                              │
│  Explicit field mappings:                                    │
│    embedding       knn_vector(EMBEDDING_DIMENSIONS,          │
│                      cosinesimil, HNSW / lucene)             │
│    text            text  (BM25, standard analyzer)           │
│    source          keyword                                   │
│    docpath         keyword                                   │
│    chunk_id        keyword                                   │
│    chunk_idx       integer  (mapped, not populated)          │
│    page_number     integer                                   │
│    section_heading text                                      │
│    element_type    keyword                                   │
│    is_image_table  boolean                                   │
│    metadata        object   (dynamic)                        │
│  (cleaned_text and sector_id are dynamically mapped)         │
│                                                              │
│  _meta (embedding stamp for reindex detection):              │
│    embedding_model, embedding_provider ("openrouter"),       │
│    embedding_dimensions                                      │
└──────────────────────────────────────────────────────────────┘
```

`docpath` and `source` are stored repo-root-relative (`shared/path_utils.to_relative`). Sector documents are uploaded via `POST /upload-sector-document`, saved under `data/sector_documents/<sector_id>/`, and indexed with `sector_id` set; the MCP `index_pdf` tool indexes without a `sector_id`.

**Re-index detection:** `needs_reindex()` compares the index's `_meta` stamp with the current `EMBEDDING_MODEL` / `EMBEDDING_DIMENSIONS` (provider fixed to `openrouter`). On mismatch, only the affected PDF's documents are deleted (`delete_by_query` on `docpath`) and re-indexed; the index itself is not recreated.

---

## 5. Search at Query Time

```
query_text: str
   │
   ├─► embed_query(query_text)  →  query_vector
   │
   └─► search_mode == "hybrid"  (OPENSEARCH_SEARCH_MODE default)
         hybrid_query():
         {
           "query": { "hybrid": { "queries": [
               { bool: must=match(text),  filter=F },     ← lexical (BM25)
               { bool: must=knn(embedding, k=2×topk), filter=F }  ← semantic
           ]}},
           "size": topk
         }
         params = {"search_pipeline": "rag_hybrid_pipeline"}

       search_mode == "cosine"
         cosine_query():  knn(embedding, k=topk, filter=F), size=topk
         (no search pipeline)

   F = {"term":   {"docpath": <pdf>}}                              (query_pdf_rag)
       {"prefix": {"docpath": "data/sector_documents/<sector_id>/"}}  (query_sector_rag)
   │
   ▼
┌──────────────────────────────────────────────────────────────┐
│  rag_hybrid_pipeline  (ensure_pipeline() on every index/query)│
│                                                              │
│  Tries RRF first (OpenSearch 2.12+ neural-search):           │
│    phase_results_processors:                                 │
│      score-ranker-processor / combination.technique: rrf     │
│                                                              │
│  Falls back to min-max normalisation:                        │
│    normalization-processor:                                  │
│      technique: min_max                                      │
│      combination: arithmetic_mean                            │
│      weights: [0.4 BM25, 0.6 kNN]                            │
└──────────────────────────────────────────────────────────────┘
   │
   ▼
hits  →  list[RagChunk]
         • chunk, chunk_id, cleaned_text
         • score          (RRF / normalised score, or cosine score; rounded to 4 dp)
         • source_type    (pdf)
         • source_path
         • page_number, section_heading
         • element_type, is_image_table
         • metadata
```

The pipeline name is the `PIPELINE_NAME` constant in `shared/opensearch_utils.py` (same value as `OPENSEARCH_PIPELINE` in `config.py`).

In the coordinator (`coordinator/pipeline.py`), retrieval runs in parallel: the request's sector (`RAG_TOP_K=25`), the cross-sector folder `produktuebergreifende_kriterien` (`CROSS_SECTOR_TOP_K=10`), and one `query_pdf_rag` call per uploaded PDF. With `USE_RERANKER=true` each source fetches 2× and results are reranked (`shared/reranker.py`).

---

## 6. Index Lifecycle

```
index_pdf(docpath)
        │
        ▼
  ensure_index()         create pdf_rag with knn settings + mappings (if missing)
  ensure_pipeline()      PUT rag_hybrid_pipeline (RRF, else min_max)
  needs_reindex()?
    NO  → count(docpath) > 0 ? return existing count (skip)
    YES → delete this PDF's docs
  parse → enrich image tables → embed → bulk insert

query_pdf_rag(docpath)
    index missing        → index_pdf()
    needs_reindex()      → delete PDF docs, index_pdf()
    count(docpath) == 0  → index_pdf()
    then search

query_sector_rag(sector_id)
    index missing        → return []   (no auto-indexing)
    else search with docpath prefix filter
```

PDF documents for an analysis are removed via `POST /cleanup-documents`; web chunks via `POST /cleanup-web-chunks` (`delete_by_query` on `analysis_id`).

---

## 7. Key Config Values (`config.py`)

| Parameter | Default | Env var | Per-run override key |
|-----------|---------|---------|---------------------|
| `PDF_PARSER_STRATEGY` | `docling` | `PDF_PARSER_STRATEGY` | `pdf_parser_strategy` |
| `PDF_PARSER_LLM_MODEL` | `VISION_MODEL` | `PDF_PARSER_LLM_MODEL` | — |
| `PDF_PARSER_LLM_MAX_TOKENS` | `16384` | `PDF_PARSER_LLM_MAX_TOKENS` | — |
| `CHUNK_SIZE` | `1000` tokens | — | `chunk_size` |
| `CHUNK_OVERLAP` | `100` tokens | — | `chunk_overlap` |
| `MIN_TOKENS_PER_CHUNK` | `20` | — | `min_tokens_per_chunk` |
| `MIN_CHUNK_CHARS` | `50` | — | — |
| `TOKENIZER_ENCODING` | `cl100k_base` | `TOKENIZER_ENCODING` | — |
| `EMBEDDING_MODEL` | `qwen/qwen3-embedding-0.6b` | `EMBEDDING_MODEL` | — |
| `EMBEDDING_DIMENSIONS` | `4096` | `EMBEDDING_DIMENSIONS` | — |
| `EMBED_HEADING_PREFIX` | `True` | — | — |
| `VISION_MODEL` | `anthropic/claude-haiku-4.5` | `VISION_MODEL` | — |
| `VISION_MAX_TOKENS` | `4096` | `VISION_MAX_TOKENS` | — |
| `EMBED_IMAGE_TABLES` | `true` | `EMBED_IMAGE_TABLES` | — |
| `OPENSEARCH_HOST` | `localhost` | `OPENSEARCH_HOST` | — |
| `OPENSEARCH_PORT` | `9200` | `OPENSEARCH_PORT` | — |
| `OPENSEARCH_USER` / `OPENSEARCH_PASSWORD` | `""` (no auth) | same | — |
| `OPENSEARCH_SEARCH_MODE` | `hybrid` | `OPENSEARCH_SEARCH_MODE` | `search_mode` |

Per-run overrides are applied via `shared/run_config.py` `resolve()` so concurrent pipeline runs stay isolated. `min_tokens_per_chunk` is resolved by the indexer but is not listed in `shared/configurable_params.py`.

---

## 8. Relevant Source Files

| File | Role |
|------|------|
| `shared/pdf_parsers/base.py` | `PDFParser` ABC, `DocElement`, `deep_clean`, `get_parser()` |
| `shared/pdf_parsers/docling_parser.py` | Docling HybridChunker parser + table extraction + pypdf fallback |
| `shared/pdf_parsers/pypdf_parser.py` | pypdf + tiktoken parser |
| `shared/pdf_parsers/llm_parser.py` | OpenRouter LLM OCR parser |
| `shared/docling_parser.py` | Backward-compatibility shim |
| `shared/chunker.py` | Tiktoken sentence-boundary splitter |
| `shared/embedder.py` | OpenRouter embedding calls + `build_embed_text` |
| `shared/image_table_enricher.py` | Post-indexing vision enrichment of image tables |
| `shared/opensearch_utils.py` | Client, index lifecycle, embedding stamp, hybrid pipeline, query builders |
| `mcp_servers/pdf_rag/indexer.py` | PDF indexing + per-PDF and per-sector querying |
| `mcp_servers/web_rag/indexer.py` | `web_rag` key-value indexing and lookup |
| `config.py` | All defaults and env var bindings |
