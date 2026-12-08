# GRIPS

GRIPS generates evidence-grounded sustainability criteria for Swiss public procurement. This repository contains the React/FastAPI application in [`implementation/`](implementation/) and the retrieval, generation, and evaluation services in [`rag_pipeline/`](rag_pipeline/).

## Quick start

Install Docker with Compose v2. Running the full stack does not require a host Python or Node installation. The helper scripts below use Bash, Python 3, and curl.

From the repository root:

```bash
cd implementation
cp .env.example .env
```

Set distinct values for `SECRET_KEY`, `JWT_SECRET_KEY`, and `ADMIN_PASS` in `.env`. You can generate each with `python3 -c 'import secrets; print(secrets.token_hex(32))'`. Set `OPENROUTER_API_KEY` for document embeddings, generation, reranking, and judging. Set `TAVILY_API_KEY` if you want runs to complete when the pipeline falls back to web search.

```bash
docker compose up -d --build
docker compose ps
curl -fsS http://localhost:5002/api/health
curl -fsS http://localhost:8000/health
```

Open [the web interface](http://localhost:5173). Sign in as `admin` with the `ADMIN_PASS` you set before the first startup. The application creates that user on a fresh database. API docs are available for the [web backend](http://localhost:5002/docs) and [RAG service](http://localhost:8000/docs).

## Frontend development

The React/Vite frontend is in [`implementation/frontend/`](implementation/frontend/). Use Node.js 20.19+ on the 20.x line or Node.js 22.12+.

With `implementation/.env` configured as above, run the backend and its dependencies in Docker. Stop the Compose frontend first if the full stack is already running, so Vite can use port 5173. From the repository root, run `docker compose -f implementation/docker-compose.yml stop frontend` to stop just that service.

```bash
# From the repository root
docker compose -f implementation/docker-compose.yml up -d --build backend

cd implementation/frontend
test -f .env || cp .env.example .env
npm ci
npm run dev -- --port 5173 --strictPort
```

Open [http://localhost:5173](http://localhost:5173). The example sets `VITE_API_URL=http://localhost:5002`; use the backend origin without a trailing slash or `/api` suffix. The frontend appends `/api/…` to its requests. The backend allows the local frontend origin on port 5173.

Run `npm run build` from `implementation/frontend/` to generate `dist/`. Vite reads `VITE_API_URL` at build time. See the [frontend README](implementation/frontend/README.md) for the preview command and source layout.

## Generate a catalog

1. In the web interface, select a sector and upload one or more reference PDFs through the sector management page. Uploading there indexes the PDFs in OpenSearch for the selected sector. The cross-sector guidance category is available for shared reference documents.
2. Open the criteria generation page and select the same sector, a prompt template, and a strategy. Run the pipeline, then download the catalog or open the evaluation page.

For installations that already have a corpus arranged as `WDG_…/sources/*.pdf`, the [sector seeding script](implementation/misc/seed-sector-documents.sh) maps its directories to the application's sector identifiers. Use your authorized copy of the reference documents.

```bash
# From implementation/. The API and RAG service must be running.
set -a
. ./.env
set +a
LITERATURE_BASE=/absolute/path/to/corpus bash misc/seed-sector-documents.sh
```

## Run from the command line

Generate and judge one catalog after indexing PDFs for that sector. Run the following from `implementation/`, with the environment loaded as above.

```bash
SECTORS=ernaehrung STRATEGIES=standard bash misc/run-experiments-batch.sh
```

The command uses the starter prompt and the model settings in [`experiment-base.json`](implementation/misc/experiment-base.json). Set `PROMPT_TEMPLATE_ID` to use an existing prompt from your installation or `BASE_CONFIG` to use a different experiment config. If the admin account has two-factor authentication enabled, set `TOTP_SECRET` for unattended batches. The run exports a ZIP with generated criteria, evaluation JSON, and metadata. ZIPs are grouped by sector under `experiment-bundles/` at the repository root. Use `OUT_ROOT` to choose another directory.

Leaving `SECTORS` and `STRATEGIES` unset selects all 13 sectors and eight strategies. To write the 104 request JSON files without calling any service:

```bash
DRY_RUN=1 OUT_ROOT=../experiment-bundles/plan bash misc/run-experiments-batch.sh
```

| Strategy in the paper | CLI value |
| --- | --- |
| Standard | `standard` |
| Reduced | `experimental` |
| Top-down | `cot_topdown` |
| Bottom-up | `cot_bottomup` |
| Depth-first | `tot_dfs` |
| Breadth-first | `tot_bfs` |
| Reverse | `tot_bfs_reverse` |
| Bundled | `tot_bfs_bundled` |

## Stop or troubleshoot

```bash
docker compose logs --tail=100 backend rag-pipeline rag-mcp-server opensearch
docker compose down
```

For a provider error, check your API credentials and whether the configured model is available to your account. The embedding dimension must match the OpenSearch index. Choose the embedding model before ingesting documents.

See the [application README](implementation/README.md) for component details or the [pipeline README](rag_pipeline/README.md) for standalone RAG setup and API examples.

## Source snapshots

- Application · [`c32ad34`](https://github.com/MA-Niklas-Schmidt/implementation/tree/c32ad34e943426e671e04fc6dda00d1d0f77e529)
- RAG pipeline · [`391db9a`](https://github.com/MA-Niklas-Schmidt/rag_pipeline/tree/391db9ad2056e41e8114a8c9c2356a83de161712)
