# Docker Setup Guide

This project can be run in Docker for both development and production environments.

## Prerequisites

- Docker installed ([Get Docker](https://docs.docker.com/get-docker/))
- Docker Compose installed (included with Docker Desktop)

## Development Mode

Run the development server with hot reload:

```bash
# Using docker-compose (recommended)
docker-compose up frontend-dev

# Or using docker directly
docker build -f Dockerfile.dev -t frontend-dev .
docker run -p 5173:5173 -v $(pwd):/app -v /app/node_modules frontend-dev
```

Access the app at: `http://localhost:5173`

**Features:**
- Hot reload enabled
- Source files mounted as volume
- Runs Vite dev server

## Production Mode

Build and run the optimized production version:

```bash
# Using docker-compose (recommended)
docker-compose up frontend-prod

# Or using docker directly
docker build -t frontend-prod .
docker run -p 8080:80 frontend-prod
```

Access the app at: `http://localhost:8080`

**Features:**
- Optimized production build
- Served with nginx
- Gzip compression enabled
- Static asset caching

## Useful Commands

```bash
# Build without running
docker-compose build frontend-dev
docker-compose build frontend-prod

# Run in detached mode (background)
docker-compose up -d frontend-dev

# View logs
docker-compose logs -f frontend-dev

# Stop containers
docker-compose down

# Remove containers and volumes
docker-compose down -v

# Rebuild from scratch
docker-compose build --no-cache frontend-prod
```

## File Structure

- `Dockerfile` - Production build (multi-stage with nginx)
- `Dockerfile.dev` - Development build (Vite dev server)
- `docker-compose.yml` - Orchestration for both environments
- `nginx.conf` - Nginx configuration for SPA routing
- `.dockerignore` - Files to exclude from Docker context

## Notes

- Development mode mounts your local files, so changes are reflected immediately
- Production mode builds a static version served by nginx
- Both modes handle React Router properly for client-side routing
