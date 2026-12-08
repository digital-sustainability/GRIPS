# Frontend

React + Vite frontend for GRIPS (Grounded Retrieval in Procurement Sustainability). Provides a responsive UI for authentication (including TOTP 2FA), user/sector management, criteria generation via a RAG pipeline, and evaluation of results.

## Technology Stack

- React 19
- Vite 7
- Material-UI 7 (MUI)
- React Router 7
- Emotion (CSS-in-JS)

## Project Structure

```
frontend/
├── public/                        # Static assets served as-is
├── src/
│   ├── main.jsx                   # Application entry point
│   ├── App.jsx                    # Root component and route definitions
│   ├── App.css                    # Global app styles
│   ├── index.css                  # Base/reset styles
│   ├── config.js                  # Configuration (API base URL)
│   ├── theme.js                   # MUI theme customisation
│   │
│   ├── assets/                    # Images and static assets
│   │
│   ├── context/
│   │   ├── AuthContext.jsx        # Auth state: current user, login/logout, token refresh
│   │   ├── authContextObject.js   # Context object creation
│   │   └── useAuth.js             # useAuth() convenience hook
│   │
│   ├── components/                # Reusable UI components
│   │   ├── AdminRoute.jsx         # Route guard: admin users only
│   │   ├── ProtectedRoute.jsx     # Route guard: authenticated users only
│   │   ├── TwoFactorRequiredRoute.jsx  # Route guard: 2FA-verified users only
│   │   ├── Layout.jsx             # Page shell (header + content area)
│   │   ├── Header.jsx             # Top navigation bar
│   │   ├── Content.jsx            # Main content wrapper
│   │   ├── PageHeader.jsx         # Reusable page header with breadcrumbs and actions
│   │   ├── AppButton.jsx          # Styled button component
│   │   ├── LoginForm.jsx          # Username/password login form
│   │   ├── TwoFactorCodeForm.jsx  # TOTP code entry form (post-login 2FA step)
│   │   ├── TwoFactorSetupDialog.jsx  # QR code + setup flow dialog
│   │   ├── SearchableModelSelect.jsx # Searchable dropdown for AI model selection
│   │   ├── ChunkPreviewModal.jsx     # Preview RAG source chunks for a result row
│   │   │
│   │   ├── admin/
│   │   │   ├── UserListCard.jsx          # Table of all users
│   │   │   ├── CreateUserCard.jsx        # Form to create a new user
│   │   │   ├── EditUserCard.jsx          # Form to edit an existing user
│   │   │   ├── GlobalTemplatesCard.jsx   # Manage global prompt templates
│   │   │   ├── SectorManagementCard.jsx  # Sector list + document upload/delete UI
│   │   │   └── SectorDocumentsDialog.jsx # Dialog for viewing/managing sector documents
│   │   │
│   │   ├── dashboard/
│   │   │   ├── QuickActionsCard.jsx      # Quick navigation actions
│   │   │   ├── RecentAnalysisItem.jsx    # Single recent analysis row
│   │   │   ├── UserInfoCard.jsx          # Logged-in user summary
│   │   │   └── WelcomeCard.jsx           # Dashboard welcome panel
│   │   │
│   │   ├── evaluation/
│   │   │   ├── EvaluationCharts.jsx      # Radar/bar charts for evaluation metrics
│   │   │   ├── EvaluationConfigCard.jsx  # Evaluation run configuration card
│   │   │   └── EvaluationResultTable.jsx # Per-row evaluation scores table
│   │   │
│   │   └── generatecriteria/
│   │       ├── ConfigurationCard.jsx         # Model, sector, and template selection
│   │       ├── TemplateManager.jsx           # List and manage user prompt templates
│   │       ├── CreateTemplateDialog.jsx
│   │       ├── EditTemplateDialog.jsx
│   │       ├── DeleteTemplateDialog.jsx
│   │       ├── FileUploader.jsx              # File upload input for analysis documents
│   │       ├── MonitorCard.jsx               # Real-time SSE progress monitor
│   │       ├── GeneratedCriteriaTable.jsx    # Sortable/filterable results table with PDF export
│   │       ├── AllChunksPreviewModal.jsx     # Preview all chunks for an analysis
│   │       ├── AdvancedSettingsAccordion.jsx # Collapsible advanced pipeline config
│   │       └── ResizeHandle.jsx              # Drag handle for resizable panels
│   │
│   ├── hooks/                     # Custom React hooks
│   │   ├── useServices.js         # Access shared service instances via context
│   │   ├── admin/
│   │   │   ├── useUsers.js            # User CRUD logic for admin dashboard
│   │   │   └── useGlobalTemplates.js  # Global template management logic
│   │   └── generatecriteria/
│   │       ├── useTemplates.js        # User-specific template management logic
│   │       ├── useAnalysisStream.js   # SSE stream subscription for analysis progress
│   │       ├── useConfigSchema.js     # Fetch pipeline configuration schema
│   │       └── useOpenRouterModels.js # Fetch available AI models from backend
│   │
│   ├── pages/                     # Top-level route pages
│   │   ├── LandingPage.jsx        # Public landing page
│   │   ├── LoginPage.jsx          # Login page (username/password)
│   │   ├── SetupTwoFactorPage.jsx # TOTP 2FA setup flow (QR code + verification)
│   │   ├── Dashboard.jsx          # Authenticated user dashboard (recent analyses, quick actions)
│   │   ├── AdminDashboard.jsx     # Admin dashboard (users, global templates, sectors)
│   │   ├── GenerateCriteria.jsx   # Full criteria generation workflow
│   │   ├── Evaluation.jsx         # Evaluation results for an analysis run
│   │   └── InfoPage.jsx           # Informational / about page
│   │
│   ├── services/                  # API service layer
│   │   ├── adminService.js            # User CRUD and global template management
│   │   ├── analysisService.js         # Analysis CRUD, start run, SSE stream
│   │   ├── evaluationService.js       # Trigger evaluation + fetch results
│   │   ├── generatedCriteriaService.js # Fetch and update generated criteria rows
│   │   ├── sectorService.js           # Sector list + document upload/delete
│   │   └── templateService.js         # User prompt template CRUD
│   │
│   └── utils/
│       └── exportPdf.js              # html2canvas + jsPDF evaluation PDF export (row-aware page slicing)
│
├── index.html                     # HTML entry point
├── vite.config.js                 # Vite configuration
├── eslint.config.js               # ESLint configuration
├── package.json                   # Dependencies and scripts
├── Dockerfile                     # Production Docker image
├── Dockerfile.dev                 # Development Docker image
├── nginx.conf                     # Nginx config for production container
├── docker-compose.yml             # Docker Compose configuration
└── README.md                      # This file
```

## Quick Start

### With Docker (recommended)

```bash
# From the root implementation directory
docker-compose up -d frontend
```

The app will be available at http://localhost:5173 with hot reload enabled.

### Without Docker

```bash
cd frontend
npm install
npm run dev
```

## Available Scripts

| Command | Description |
|---|---|
| `npm run dev` | Start development server with HMR |
| `npm run build` | Build for production |
| `npm run preview` | Preview the production build locally |
| `npm run lint` | Run ESLint |

## Environment Variables

Create a `.env` file in the `frontend/` directory:

```bash
# Development
VITE_API_URL=http://localhost:5002

# Production (when served behind nginx)
VITE_API_URL=/api
```

`config.js` reads `VITE_API_URL` and exports it for use across the app.

## Key Concepts

### Authentication & 2FA

`AuthContext.jsx` manages global auth state:
- Login / logout
- Storing and refreshing JWT tokens
- Exposing the current user to all components via `useContext`

When a user has 2FA enabled, login redirects to a TOTP code entry step before issuing tokens. Users can set up 2FA from their profile via `SetupTwoFactorPage.jsx`.

### Route Guards

- `ProtectedRoute.jsx` — redirects unauthenticated users to `/login`
- `AdminRoute.jsx` — redirects non-admin users to `/dashboard`
- `TwoFactorRequiredRoute.jsx` — enforces 2FA verification for sensitive routes

### Service Layer

All API communication goes through `services/`, keeping components free of fetch logic:
- `adminService.js` — user CRUD and global template management
- `analysisService.js` — analysis lifecycle and SSE streaming
- `evaluationService.js` — evaluation runs and results
- `generatedCriteriaService.js` — criteria row retrieval and updates
- `sectorService.js` — sector list and document management
- `templateService.js` — user-specific prompt template CRUD

OpenRouter model lists are fetched directly via the `useOpenRouterModels` hook against `/api/openrouter-models`.

### Criteria Generation Flow

1. User selects a sector, AI model, and prompt template in `ConfigurationCard`
2. Optionally uploads additional documents via `FileUploader`
3. Configures advanced pipeline settings via `AdvancedSettingsAccordion`
4. Starts the analysis; `MonitorCard` subscribes to the SSE stream and shows live progress
5. Results appear in `GeneratedCriteriaTable` (sortable, filterable, exportable to PDF)
6. Individual rows link to `ChunkPreviewModal` to inspect the RAG source chunks

### Evaluation

`Evaluation.jsx` loads evaluation metrics for a completed analysis and renders:
- `EvaluationConfigCard` — run configuration summary
- `EvaluationCharts` — radar + bar charts across the five LLM-judged dimensions (Fachlichkeit, Vollständigkeit, Nachweisbarkeit, Sprache & Form, Faktenbasis), plus chunk-retrieval, lexical-diversity (TTR), cross-row Jaccard and table-similarity metrics; `pdfMode` prop hides charts not wanted in the exported report
- `EvaluationResultTable` — per-row scores with expandable rationales
- PDF export through `utils/exportPdf.js` (row-aware page slicing keeps table rows from breaking across pages)

### Theming

MUI theme customisation lives in `theme.js`. See [`documentation/frontend/THEME_GUIDE.md`](../documentation/frontend/THEME_GUIDE.md) for the full colour palette and design tokens.
