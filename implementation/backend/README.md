# GRIPS — Backend

FastAPI-based REST API for GRIPS (Grounded Retrieval in Procurement Sustainability). Handles authentication (including TOTP 2FA), user management, sector/document management, analysis runs, RAG pipeline orchestration, and evaluation.

## Technology Stack

- **FastAPI 0.115** + Uvicorn (ASGI)
- **SQLAlchemy 2.0** — ORM, SQLite database
- **python-jose** — JWT (HS256)
- **bcrypt** — password hashing
- **pyotp + qrcode** — TOTP two-factor authentication
- **Pydantic / pydantic-settings** — validation & config
- **python-multipart** — file upload support
- **requests** — RAG pipeline HTTP calls

## Project Structure

```
backend/
├── main.py                       # FastAPI app factory, lifespan startup (DB init, seeding)
├── run.py                        # Legacy entry point (kept for compatibility)
├── entrypoint.sh                 # Docker entrypoint (init_db + uvicorn/gunicorn)
├── requirements.txt
├── Dockerfile                    # Production Docker image
├── Dockerfile.dev                # Development Docker image (hot reload)
├── docker-compose.yml
├── .env.example
│
├── app/
│   ├── config.py                 # Settings via pydantic-settings (reads .env)
│   ├── database.py               # SQLAlchemy engine, SessionLocal, Base, get_db()
│   ├── dependencies.py           # JWT helpers, FastAPI auth dependencies
│   │
│   ├── models/
│   │   ├── __init__.py           # Re-exports all models
│   │   ├── user.py               # User (username, email, password hash, is_admin, 2FA fields)
│   │   ├── prompt_template.py    # Global prompt templates
│   │   ├── user_prompt_template.py # Per-user copies of prompt templates
│   │   ├── analysis.py           # Analysis, AnalysisInput, AnalysisDocument,
│   │   │                         #   AnalysisOutput, AnalysisOutputRow, EvaluationRun
│   │   └── sector.py             # Sector + SectorDocument
│   │
│   ├── routes/
│   │   ├── __init__.py           # Imports and re-exports all routers
│   │   ├── auth.py               # /api/auth/* — login, 2FA, refresh, me, logout
│   │   ├── users.py              # /api/users/* — admin user CRUD
│   │   ├── analyses.py           # /api/analyses/* — lifecycle, SSE stream, evaluate, duplicate, rerun, cost summary
│   │   ├── sectors.py            # /api/sectors/* — sector CRUD + document list/upload/delete
│   │   ├── chunks.py             # /api/chunks/* — RAG chunk metadata, image, PDF, web preview (proxied)
│   │   ├── rows.py               # /api/analysis-output-rows/* and /api/generated-criteria
│   │   ├── prompt_templates.py   # /api/prompt-templates/* — user & global templates
│   │   ├── experiments.py        # /api/experiments/run — admin thesis workflow (returns ZIP)
│   │   └── api.py                # /api/ — ping, health, root info, pipeline config, OpenRouter models
│   │
│   ├── services/
│   │   ├── evaluation.py         # Evaluation metrics (chunk stats, length, TTR, Jaccard) + run_evaluation_pipeline
│   │   ├── event_store.py        # In-memory SSE event store for streaming analysis progress
│   │   ├── experiment_bundle.py  # Builds the experiment ZIP (criteria, evaluation, manifest, artifacts)
│   │   ├── phoenix_client.py     # Arize Phoenix integration for observability
│   │   ├── pipeline_runner.py    # Background thread: calls RAG pipeline, stores results
│   │   └── rag_pipeline.py       # HTTP client for the external RAG pipeline service
│   │
│   └── utils/
│       ├── __init__.py
│       ├── auth_helpers.py       # JWT decode helpers
│       ├── decorators.py         # admin_required decorator
│       ├── error_handlers.py     # Global FastAPI exception handlers
│       ├── exceptions.py         # Custom exception classes
│       └── validators.py         # Input validation functions
│
├── scripts/
│   ├── __init__.py
│   └── init_db.py                # Standalone DB initialisation (run before app start)
│
└── data/
    └── app.db                    # SQLite database (created at runtime)
```

## Prerequisites

- Docker installed ([Get Docker](https://docs.docker.com/get-docker/))
- Docker Compose installed (included with Docker Desktop)

## Quick Start

### Development Mode (hot reload)

```bash
docker-compose up backend-dev
```

Access the API at `http://localhost:5002`  
Swagger UI: `http://localhost:5002/docs`

### Production Mode

```bash
docker-compose up backend-prod
```

## API Endpoints

### Utility

#### `GET /api/`
API information.

#### `GET /api/ping`
Basic health check. Returns `{"status": "success", "message": "pong"}`.

#### `GET /api/health`
Service health status.

#### `GET /api/openrouter-models`
List available AI models (proxied from OpenRouter, cached in-process). Requires valid access token.

#### `GET /api/pipeline-config-schema`
Pipeline configuration override schema (proxied from the RAG pipeline).

---

### Authentication (`/api/auth`)

#### `POST /api/auth/login`
Authenticate. Returns tokens on success, or a `challenge_token` when 2FA is enabled.

```json
{ "username": "admin", "password": "the value of `ADMIN_PASS`" }
```

#### `POST /api/auth/verify-2fa`
Complete 2FA login.

```json
{ "challenge_token": "<token>", "totp_code": "123456" }
```

#### `POST /api/auth/refresh`
Exchange a refresh token for a new access token.  
`Authorization: Bearer <refresh_token>`

#### `GET /api/auth/me`
Get the current user's profile.  
`Authorization: Bearer <access_token>`

#### `POST /api/auth/logout`
Logout (client-side token removal).

#### `POST /api/auth/2fa/setup`
Generate a TOTP secret and provisioning URI / QR payload. Requires valid access token.

#### `POST /api/auth/2fa/confirm`
Confirm setup and enable 2FA for the current user.

```json
{ "totp_code": "123456" }
```

#### `POST /api/auth/2fa/disable`
Disable 2FA for the current user.

```json
{ "totp_code": "123456" }
```

---

### User Management (`/api/users`) — Admin Only

#### `GET /api/users`
List all users. Query params: `active_only`, `admin_only`.

#### `POST /api/users`
Create a new user.

#### `GET /api/users/:id`
Get a user by ID.

#### `PUT /api/users/:id`
Update a user (all fields optional).

#### `DELETE /api/users/:id`
Delete a user (cannot delete own account).

---

### Sector Management (`/api/sectors`) — Admin for writes

#### `GET /api/sectors`
List all sectors with document counts.

#### `POST /api/sectors`
Create a sector. Admin only.

#### `PATCH /api/sectors/:id`
Update sector metadata. Admin only.

#### `DELETE /api/sectors/:id`
Delete a sector. Admin only.

#### `GET /api/sectors/:id/documents`
List documents attached to a sector.

#### `POST /api/sectors/:id/documents`
Upload one or more documents (multipart). Admin only.

#### `DELETE /api/sectors/:id/documents/:doc_id`
Remove a document from a sector. Admin only.

---

### Analyses (`/api/analyses`)

#### `POST /api/analyses/start`
Start a new analysis run. Multipart form: files + configuration fields  
(`prompt_template_id`, `name`, `sector_id`, `model_id`, `config`, `notes`).

#### `GET /api/analyses`
List the current user's analyses.

#### `GET /api/analyses/cost-summary`
Aggregate token usage and cost across the user's analyses.

#### `GET /api/analyses/:id`
Get analysis details including active output rows.

#### `PATCH /api/analyses/:id`
Update analysis metadata and AnalysisInput fields.

#### `DELETE /api/analyses/:id`
Delete an analysis and all related data (also cleans up pipeline-side documents).

#### `POST /api/analyses/:id/duplicate`
Clone an analysis (input + accepted rows) under the current user.

#### `POST /api/analyses/:id/rerun`
Re-execute the pipeline on the existing analysis, replacing the active output.

#### `POST /api/analyses/:id/cancel`
Cancel a running analysis (sets cancellation flag for the background thread).

#### `GET /api/analyses/:id/stream?token=<access>`
Server-Sent Events stream of real-time generation progress (token via query param).

#### `POST /api/analyses/:id/evaluate`
Trigger an LLM-judged evaluation run and persist an `EvaluationRun` row.

#### `GET /api/analyses/:id/evaluations`
List persisted evaluation runs for an analysis.

#### `GET /api/analyses/:id/spans`
Query Phoenix tracing spans for the analysis time window.

---

### Output Rows

#### `PATCH /api/analysis-output-rows/:row_id`
Update or change the status of an output row. Accepts camelCase field names mapped to snake-case DB columns by `field_map` in `rows.py`.

#### `GET /api/generated-criteria?analysis_id=<id>`
Active-output rows for an analysis with status ≠ `declined`.

---

### Chunks (`/api/chunks`, proxied to the RAG pipeline)

#### `GET /api/chunks/:id`
Chunk metadata (bbox, page, source).

#### `GET /api/chunks/:id/image`
Table screenshot PNG.

#### `GET /api/chunks/:id/pdf`
Source PDF.

#### `GET /api/chunks/:id/web-preview`
Web-source preview proxied from the pipeline.

---

### Prompt Templates (`/api/prompt-templates`)

#### `GET /api/prompt-templates`
Get the current user's templates (auto-syncs any new global templates).

#### `POST /api/prompt-templates`
Create a user-specific template.

#### `PUT /api/prompt-templates/:id`
Update a user template's text.

#### `DELETE /api/prompt-templates/:id`
Delete a user template.

#### `GET /api/prompt-templates/global`
List all global templates. Admin only.

#### `POST /api/prompt-templates/admin`
Create a global template visible to all users. Admin only.

#### `DELETE /api/prompt-templates/admin/:id`
Delete a global template and all user copies of it. Admin only.

---

### Experiments (`/api/experiments`) — Admin Only

#### `POST /api/experiments/run`
JSON body. Runs generation and evaluation synchronously and returns a ZIP (`application/zip`) bundle containing `generated-criteria.json`, `evaluation.json`, `manifest.json`, and a `run-artifacts/` directory (tot tree HTML, prompts, debug dumps from the shared `RAG_OUTPUTS_DIR`). Use a long client timeout — the underlying RAG call timeout is 3600 s. Body fields: `prompt_template_id` (required), `evaluation_model`, `name`, `sector_id`, `model_id`, `config` (with optional `overrides`), `notes`, `input_notes`.

---

## Database Schema (key tables)

| Table | Description |
|---|---|
| `users` | User accounts with password hash, 2FA fields |
| `prompt_templates` | Global prompt templates |
| `user_prompt_templates` | Per-user copies (editable) |
| `analyses` | Analysis run metadata and status |
| `analysis_inputs` | Configuration snapshot for a run |
| `analysis_documents` | Files uploaded for a run |
| `analysis_outputs` | Generated output sets per run |
| `analysis_output_rows` | Individual criteria rows + chunk references |
| `sectors` | Procurement sectors |
| `sector_documents` | Documents uploaded to sectors |
| `evaluation_runs` | Stored evaluation metrics per analysis |

---

## Local Development (without Docker)

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python scripts/init_db.py
uvicorn main:app --reload --port 5002
```

## Environment Variables

See `.env.example`. Key variables:

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:////app/data/app.db` | SQLAlchemy DB URL |
| `JWT_SECRET_KEY` | — | Sign JWT tokens (change in prod) |
| `JWT_ACCESS_TOKEN_EXPIRES` | `900` | Access token TTL (seconds) |
| `JWT_REFRESH_TOKEN_EXPIRES` | `604800` | Refresh token TTL (seconds) |
| `BCRYPT_LOG_ROUNDS` | `12` | bcrypt cost factor |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins |
| `RAG_PIPELINE_URL` | `http://localhost:8000` | External RAG pipeline base URL |
| `PHOENIX_URL` | `http://localhost:6006` | Arize Phoenix observability URL |

## Docker Commands

```bash
# Build
docker-compose build backend-dev

# Run in background
docker-compose up -d backend-dev

# View logs
docker-compose logs -f backend-dev

# Stop
docker-compose down

# Rebuild from scratch
docker-compose build --no-cache backend-dev
```
