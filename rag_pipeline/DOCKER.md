# Docker Setup Guide

## Quick Start

### Prerequisites
- Docker Engine 20.10+
- Docker Compose 2.0+
- 4GB+ RAM available (OpenSearch alone is configured with a 512 MB JVM heap)
- API keys in `.env` file (see below)

### Environment Setup

Create `.env` file in project root. Docker Compose reads it for `${VAR}` substitution in `docker-compose.yml`; the file itself is excluded from the image by `.dockerignore`, so only variables that `docker-compose.yml` forwards reach the containers.

```bash
# Required API Keys
TAVILY_API_KEY=your_tavily_key
OPENROUTER_API_KEY=your_openrouter_key   # all LLM + embedding calls go through OpenRouter

# Optional: Override defaults (forwarded by docker-compose.yml)
EMBEDDING_MODEL=qwen/qwen3-embedding-8b
EMBEDDING_DIMENSIONS=4096
COORDINATOR_MODEL=anthropic/claude-sonnet-4-5
CHECKER_MODEL=anthropic/claude-haiku-4-5
OPENSEARCH_SEARCH_MODE=cosine            # mcp-server only; compose default is cosine
LOG_LEVEL=INFO
```

Other `config.py` settings (e.g. `EVALUATION_MODEL`, `GENERATOR_STRATEGY`, `PDF_PARSER_STRATEGY`) are not forwarded by `docker-compose.yml`; add them to the service's `environment:` block if you need to override them.

### Run with Docker Compose (Recommended)

**Start everything (FastAPI + MCP server + OpenSearch + Phoenix):**
```bash
docker compose up -d
```

**View logs:**
```bash
docker compose logs -f fastapi
docker compose logs -f mcp-server
```

**Stop everything:**
```bash
docker compose down
```

**Stop and remove data (OpenSearch index + Phoenix traces):**
```bash
docker compose down -v
```

### Manual Docker Build & Run

**Build image:**
```bash
docker build -t rag-pipeline:latest .
```

The image's default command is `python start_servers.py` (the MCP server). The FastAPI service uses the same image with `uvicorn main:app --host 0.0.0.0 --port 8000` as the command. Both need a reachable OpenSearch instance.

**Run MCP server container:**
```bash
docker run -it \
  --env-file .env \
  -e OPENSEARCH_HOST=<opensearch-host> \
  -p 8005:8005 \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/logs:/app/logs \
  rag-pipeline:latest
```

**Run FastAPI container:**
```bash
docker run -it \
  --env-file .env \
  -e OPENSEARCH_HOST=<opensearch-host> \
  -e MCP_HOST=<mcp-host> \
  -p 8000:8000 \
  -v $(pwd)/data:/app/data \
  rag-pipeline:latest \
  uvicorn main:app --host 0.0.0.0 --port 8000
```

## Architecture

### Dockerfile Highlights

- **Multi-stage build**: `builder` stage (with `build-essential`, `curl`) installs `requirements.txt` into `/root/.local`; runtime stage copies only the installed packages
- **Base image**: `python:3.11-slim`
- **Docling system libraries**: `libgl1`, `libglib2.0-0`, `libgomp1` (OpenCV / OpenMP) in both stages
- **Non-root user**: `raguser` (UID 1000)
- **Environment**: `PYTHONUNBUFFERED=1`, `PYTHONDONTWRITEBYTECODE=1`, `PIP_NO_CACHE_DIR=1`
- **Exposed port**: 8005 (MCP server)
- **Health check**: every 30s (10s timeout, 40s start period, 3 retries) — Python `urllib` GET to `http://localhost:8005/mcp/`
- **Default command**: `python start_servers.py`

### Docker Compose Stack

| Service | Container | Port | Purpose |
|---------|-----------|------|---------|
| `fastapi` | `rag-fastapi` | 8000 | FastAPI coordinator (`uvicorn main:app`) |
| `mcp-server` | `rag-mcp-server` | 8005 | Unified FastMCP server (6 tools) |
| `opensearch` | `rag-opensearch` | 9200 | Vector store (`opensearchproject/opensearch:2.19.0`, single-node, security plugin disabled) |
| `phoenix` | `phoenix` | 6006 | Arize Phoenix tracing UI + OTLP collector (`arizephoenix/phoenix:latest`) |

All services share the `rag-network` bridge network and use `restart: unless-stopped`. `fastapi` depends on `mcp-server` and `phoenix`; `mcp-server` depends on `opensearch` (start order only, no health condition).

Both app services set `PHOENIX_ENABLED=true`, `PHOENIX_ENDPOINT=http://phoenix:6006/v1/traces`, `OPENSEARCH_HOST=opensearch`, `OPENSEARCH_PORT=9200`. `fastapi` additionally sets `MCP_HOST=mcp-server`.

Embeddings are computed via OpenRouter (`shared/embedder.py`); there is no Ollama service.

### Health Checks
- **fastapi**: HTTP GET on `http://127.0.0.1:8000/health` (30s interval, 30s start period)
- **mcp-server**: TCP connection to `127.0.0.1:8005` (30s interval, 60s start period) — overrides the Dockerfile `HEALTHCHECK`
- **opensearch**: `_cluster/health?wait_for_status=yellow` (15s interval, 10 retries, 60s start period)
- **phoenix**: none


## Volumes

| Mount | Purpose |
|-------|---------|
| `./data` → `/app/data` (fastapi, mcp-server) | Run outputs (`data/outputs/<run-id>/`), uploads (`data/user_uploads/`), sector PDFs (`data/sector_documents/`), table images, `token_usage.json` |
| `./logs` → `/app/logs` (fastapi, mcp-server) | Log files |
| `opensearch-data` (named) | OpenSearch index data |
| `phoenix-data` (named) | Phoenix trace storage |

## Common Tasks

### View running containers
```bash
docker compose ps
```

### Execute command in container
```bash
docker compose exec fastapi python run.py
```

### Inspect container logs
```bash
docker compose logs mcp-server --tail 100
```

### Remove unused images
```bash
docker image prune -a
```

### Rebuild image (no cache)
```bash
docker compose build --no-cache
```

## Troubleshooting

### Container exits immediately
```bash
docker compose logs mcp-server
# Check for missing API keys or import errors
```

### Port already in use
```bash
# Change docker-compose.yml ports
# Or stop other services using ports 8000 / 8005 / 9200 / 6006
lsof -i :8005
```

### OpenSearch not responding
```bash
# Ensure OpenSearch container is healthy
docker compose ps
docker compose logs opensearch
curl http://localhost:9200/_cluster/health
```

### Out of memory
```bash
# Increase Docker memory limit
# Docker Desktop → Preferences → Resources
# Or on Linux: adjust cgroup limits
```

## Performance Tips

1. **Use `.dockerignore`** - Excludes `.git`, virtualenvs, `data/outputs`, `data/user_uploads`, `data/internal_docs`, `docs/`, `*.md`, `.env`, `graphify-out/` from the build context
2. **Multi-stage builds** - Build toolchain stays out of the final image
3. **Volume mounts** - Keep data outside container for persistence
4. **Restart policy** - `unless-stopped` on all services

## Security Notes

- Non-root user (UID 1000)
- No privileged mode
- OpenSearch runs with `DISABLE_SECURITY_PLUGIN=true` — do not expose port 9200 publicly
- Secrets in `.env` - use Docker secrets for production
- API keys visible in environment - use Secrets Manager in production

## Production Deployment

For production, consider:
1. Use Docker secrets for API keys
2. Implement proper logging aggregation
3. Set resource limits (CPU, memory)
4. Enable the OpenSearch security plugin
5. Remove the `/dev` router (`dev_routes.py`) from `main.py`
6. Use private Docker registry

## Building for Different Architectures

```bash
# Build for specific architecture
docker buildx build --platform linux/amd64 -t rag-pipeline:latest .
docker buildx build --platform linux/arm64 -t rag-pipeline:latest .
```
