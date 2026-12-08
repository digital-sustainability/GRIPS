# GRIPS

**GRIPS** — Grounded Retrieval in Procurement Sustainability

A production-ready full-stack web application for AI-assisted sustainability procurement criteria generation. Built with React (Vite), FastAPI, and Docker. The system lets users upload sector documents, run a RAG pipeline to generate structured procurement criteria, and evaluate the results — all behind JWT authentication with optional two-factor authentication (2FA).

## Features

### Authentication & Security
- JWT-based authentication (access + refresh tokens)
- 15-minute access tokens, 7-day refresh tokens
- Automatic token refresh (proactive & reactive)
- Bcrypt password hashing (12 rounds)
- TOTP-based two-factor authentication (optional per user, QR-code setup)
- Role-based access control (Admin / User)
- Protected routes with authentication guards
- Session persistence across page refreshes

### User Management (Admin Only)
- Full CRUD operations for users
- Create, edit, delete users
- Manage user roles (admin/user)
- Activate/deactivate accounts
- Manage global prompt templates visible to all users
- Password strength validation, email format validation, username uniqueness enforcement

### Sector & Document Management
- Predefined procurement sectors (e.g. Strom, IT Software, Ernährung, …)
- Upload documents (PDFs, text files) per sector
- Documents are chunked and stored for RAG retrieval
- Admin interface for managing sector document libraries

### Criteria Generation (RAG Pipeline)
- Select a sector, AI model (via OpenRouter), and prompt template
- Upload additional documents per analysis run
- Streams generation progress in real time via Server-Sent Events
- Results displayed in a sortable, filterable table
- Export results to PDF
- Save and manage multiple analysis runs

### Evaluation
- Run automated LLM-judged evaluation on generated criteria
- Five scored dimensions: Fachlichkeit, Vollständigkeit, Nachweisbarkeit, Sprache & Form, Faktenbasis
- Additional metrics: chunk retrieval stats, text-length stats, type-token ratio (TTR / lexical diversity), cross-row Jaccard overlap, table similarity (diversity) score
- Persisted as `EvaluationRun`; results visualised in radar/bar charts and an expandable result table; exportable as a PDF report

### Frontend
- Material-UI component library
- Responsive design
- Admin dashboard (user management, global templates, sector documents)
- User dashboard with recent analyses and quick actions
- Real-time progress monitoring for analysis runs
- Chunk preview modal for inspecting RAG source chunks

### Backend API
- RESTful API built with FastAPI
- Automatic OpenAPI/Swagger docs at `/docs`
- Comprehensive input validation via Pydantic
- Centralized error handling
- Health check endpoint
- SQLite database with persistence
- CORS protection

## Architecture

```
┌─────────────────────────────────────────────────┐
│                   User/Browser                   │
└────────────────────┬────────────────────────────┘
                     │
                     │ (Port 80/443)
                     ▼
         ┌───────────────────────┐
         │   Nginx Reverse Proxy  │  (Production only)
         │  - Routes /api → Backend│
         │  - Routes / → Frontend │
         └───────────┬─────────────┘
                     │
         ┌───────────┴──────────┐
         │                      │
         ▼                      ▼
┌─────────────────┐    ┌──────────────────┐
│   Frontend       │    │    Backend       │
│   React + Vite   │    │    FastAPI       │
│   Port: 5173     │    │    Port: 5002    │
└─────────────────┘    └────────┬─────────┘
                                │
               ┌────────────────┼────────────────┐
               ▼                ▼                ▼
   ┌──────────────────┐  ┌──────────────┐  ┌─────────────────┐
   │   RAG Pipeline   │  │  MCP Server  │  │  Arize Phoenix  │
   │   Port: 8000     │  │  Port: 8005  │  │  Port: 6006     │
   └────────┬─────────┘  └──────────────┘  └─────────────────┘
            │
            ▼
   ┌──────────────────┐
   │   OpenSearch     │
   │   Port: 9200     │
   └──────────────────┘
```

## Project Structure

```
implementation/
├── frontend/              # React frontend
│   ├── src/
│   │   ├── components/   # Reusable components (auth, admin, evaluation, generatecriteria)
│   │   ├── pages/        # Page components
│   │   ├── context/      # React context (auth)
│   │   ├── hooks/        # Custom hooks (admin, generatecriteria)
│   │   ├── services/     # API service layer
│   │   ├── config.js     # Configuration (API URL)
│   │   └── theme.js      # MUI theme customisation
│   ├── Dockerfile        # Production build
│   ├── Dockerfile.dev    # Development build
│   └── package.json
│
├── backend/              # FastAPI backend
│   ├── app/
│   │   ├── config.py         # App configuration (pydantic-settings)
│   │   ├── database.py       # SQLAlchemy engine + session
│   │   ├── dependencies.py   # JWT helpers & FastAPI dependencies
│   │   ├── models/           # SQLAlchemy ORM models
│   │   ├── routes/           # FastAPI routers (auth, users, analyses, sectors, chunks, …)
│   │   ├── services/         # Business logic (RAG pipeline, evaluation, event store)
│   │   └── utils/            # Validators, error handlers, exceptions
│   ├── main.py           # FastAPI app factory + lifespan startup
│   ├── Dockerfile        # Production build
│   ├── Dockerfile.dev    # Development build
│   ├── requirements.txt
│   └── entrypoint.sh
│
├── misc/                      # Experiment configs and helper scripts
├── documentation/             # Extended docs (API reference, deployment guides)
├── docker-compose.yml         # Development setup (includes RAG pipeline, MCP server, OpenSearch, Phoenix)
├── docker-compose.prod.yml    # Production setup
├── nginx.conf                 # Reverse proxy config
└── README.md                  # This file
```

## Quick Start

See the [repository quick start](../README.md) for the combined application and RAG stack, including API keys, admin setup, and batch commands.

### Production Mode

Run optimized production build with nginx:

```bash
docker compose -f docker-compose.prod.yml up --build
```

Access:
- Application: http://localhost (port 80)
- All requests to `/api/*` are proxied to backend
- All other requests serve the React app

### Stop Services

```bash
# Development
docker compose down

# Production
docker compose -f docker-compose.prod.yml down
```

## How Frontend-Backend Communication Works

### Development Mode

- Frontend runs on `http://localhost:5173`
- Backend runs on `http://localhost:5002`
- Frontend uses environment variable `VITE_API_URL=http://localhost:5002`
- Direct communication: Frontend → Backend
- CORS enabled on backend for cross-origin requests

### Production Mode

- Nginx runs on port 80 (and 443 for HTTPS)
- Frontend and backend are not exposed directly
- Nginx acts as reverse proxy:
  - `/` → Frontend (React app)
  - `/api/*` → Backend (FastAPI)
- Frontend uses `VITE_API_URL=/api` (relative URL)
- Single domain, no CORS issues

## Environment Variables

### Frontend (.env)

```bash
# Development
VITE_API_URL=http://localhost:5002

# Production (with nginx)
VITE_API_URL=/api
```

### Backend (.env)

```bash
SECRET_KEY=change-in-production
DATABASE_URL=sqlite:////app/data/app.db
JWT_SECRET_KEY=change-in-production
JWT_ACCESS_TOKEN_EXPIRES=900      # seconds (15 min)
JWT_REFRESH_TOKEN_EXPIRES=604800  # seconds (7 days)
BCRYPT_LOG_ROUNDS=12
CORS_ORIGINS=http://localhost:5173
RAG_PIPELINE_URL=http://rag-pipeline:8000
PHOENIX_URL=http://phoenix:6006
```

## Docker Networking

All services are in the same Docker network (`rag-network`):
- `backend` is accessible at `http://backend:5002`
- `frontend` is accessible at `http://frontend:5173`
- `rag-pipeline` is accessible at `http://rag-pipeline:8000`
- `rag-mcp-server` is accessible at `http://rag-mcp-server:8005`
- `opensearch` is accessible at `http://opensearch:9200`
- `phoenix` (observability) is accessible at `http://phoenix:6006`

## API Endpoints

### Authentication
- `POST /api/auth/login` — Login; returns tokens (or 2FA challenge if enabled)
- `POST /api/auth/verify-2fa` — Complete 2FA login with TOTP code
- `POST /api/auth/refresh` — Refresh access token
- `GET  /api/auth/me` — Get current user info
- `POST /api/auth/logout` — Logout (client-side token removal)
- `POST /api/auth/2fa/setup` — Generate TOTP secret + provisioning URI / QR payload
- `POST /api/auth/2fa/confirm` — Confirm TOTP code and enable 2FA
- `POST /api/auth/2fa/disable` — Disable 2FA

### User Management (Admin Only)
- `GET    /api/users` — List all users
- `POST   /api/users` — Create new user
- `GET    /api/users/:id` — Get user by ID
- `PUT    /api/users/:id` — Update user
- `DELETE /api/users/:id` — Delete user

### Sector Management (Admin Only for writes)
- `GET    /api/sectors` — List all sectors
- `POST   /api/sectors` — Create a sector
- `PATCH  /api/sectors/:id` — Update sector metadata
- `DELETE /api/sectors/:id` — Delete a sector
- `GET    /api/sectors/:id/documents` — List documents for a sector
- `POST   /api/sectors/:id/documents` — Upload documents to a sector
- `DELETE /api/sectors/:id/documents/:doc_id` — Remove a document

### Analyses
- `POST   /api/analyses/start` — Start a new analysis run (multipart: files + config)
- `GET    /api/analyses` — List user's analyses
- `GET    /api/analyses/cost-summary` — Aggregate token usage / cost across analyses
- `GET    /api/analyses/:id` — Get analysis details (includes active output + rows)
- `PATCH  /api/analyses/:id` — Update analysis metadata / input fields
- `DELETE /api/analyses/:id` — Delete analysis (cascades pipeline cleanup)
- `POST   /api/analyses/:id/duplicate` — Clone analysis (input + accepted rows)
- `POST   /api/analyses/:id/rerun` — Re-execute pipeline on the same analysis
- `POST   /api/analyses/:id/cancel` — Cancel a running analysis
- `POST   /api/analyses/:id/evaluate` — Trigger evaluation run; persists `EvaluationRun`
- `GET    /api/analyses/:id/evaluations` — List persisted evaluation runs
- `GET    /api/analyses/:id/stream?token=<access>` — SSE stream of generation progress
- `GET    /api/analyses/:id/spans` — Phoenix tracing spans for the analysis window

### Output Rows
- `PATCH /api/analysis-output-rows/:row_id` — Update or change status of a row (camelCase body)
- `GET   /api/generated-criteria?analysis_id=<id>` — Active-output rows (status ≠ declined)

### Chunks (proxied to the RAG pipeline)
- `GET /api/chunks/:id` — Chunk metadata (bbox, page, source)
- `GET /api/chunks/:id/image` — Table screenshot PNG
- `GET /api/chunks/:id/pdf` — Source PDF
- `GET /api/chunks/:id/web-preview` — Web-source preview

### Prompt Templates
- `GET    /api/prompt-templates` — Get user's templates (auto-syncs global ones)
- `POST   /api/prompt-templates` — Create user template
- `PUT    /api/prompt-templates/:id` — Update user template
- `DELETE /api/prompt-templates/:id` — Delete user template
- `GET    /api/prompt-templates/global` — List global templates (admin)
- `POST   /api/prompt-templates/admin` — Create global template (admin)
- `DELETE /api/prompt-templates/admin/:id` — Delete global template (admin)

### Experiments (Admin Only — thesis workflow)
- `POST /api/experiments/run` — JSON body; runs generation + evaluation synchronously and returns a ZIP (`application/zip`) with `generated-criteria.json`, `evaluation.json`, `manifest.json`, and `run-artifacts/`

### Utility
- `GET /api/` — API information
- `GET /api/ping` — Health check
- `GET /api/health` — Service health status
- `GET /api/openrouter-models` — Available AI models (proxied + cached in-process)
- `GET /api/pipeline-config-schema` — Pipeline configuration override schema

For detailed API documentation, see [`documentation/API_DOCUMENTATION.md`](./documentation/API_DOCUMENTATION.md) or visit `/docs` on the running backend.

## Development Tips

### View Logs

```bash
docker compose logs -f
docker compose logs -f backend
docker compose logs -f frontend
```

### Rebuild After Changes

```bash
docker compose build
docker compose build backend
```

### Access Container Shell

```bash
docker exec -it rag-backend bash
docker exec -it rag-frontend sh
```

## Testing

### Run Integration Tests

```bash
./misc/test-integration.sh
```

This automated test suite verifies:
- Backend health check
- Frontend accessibility
- Login authentication
- Protected endpoint access
- Admin endpoint access
- Invalid credentials handling
- CORS configuration

## Security Considerations

### Implemented
- JWT with short expiry + refresh rotation
- TOTP two-factor authentication
- Bcrypt password hashing
- CORS protection
- Input validation (Pydantic)
- SQL injection protection (SQLAlchemy ORM)
- XSS protection (React)
- Admin privilege checks on all admin routes

### Production Recommendations
- Use HTTPS (SSL/TLS)
- Set secure, random SECRET_KEY and JWT_SECRET_KEY
- Configure strict CORS_ORIGINS (not `*`)
- Implement rate limiting
- Add security headers (HSTS, CSP)
- Regular dependency updates
- Database backups

## Technology Stack

**Frontend**
- React 19
- Vite 7
- Material-UI 7
- React Router 7

**Backend**
- FastAPI 0.115
- Uvicorn (ASGI server)
- SQLAlchemy 2.0
- python-jose (JWT)
- bcrypt
- pyotp + qrcode (2FA)
- Pydantic / pydantic-settings

**Infrastructure**
- Docker & Docker Compose
- Nginx (production reverse proxy)
- SQLite database

## Documentation

Complete documentation is available in the [`documentation/`](./documentation/) directory:

- [API Documentation](./documentation/API_DOCUMENTATION.md) — Full API reference
- [Deployment Guide](./documentation/DEPLOYMENT.md) — Production deployment
- [Railway Deployment](./documentation/RAILWAY_DEPLOYMENT.md) — Deploy to Railway.app
- [User Guide](./documentation/USER_GUIDE.md) — End-user documentation
- [Theme Guide](./documentation/frontend/THEME_GUIDE.md) — Colour palette and design tokens

## Support

For issues or questions, create an issue on GitHub or contact the development team.
