# Multi-stage build for RAG Pipeline
# Stage 1: Builder
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build dependencies
# libgl1 + libglib2.0-0: required by OpenCV used internally by Docling
# libgomp1: required for OpenMP parallelism in ML libs (Docling table model)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.lock .
RUN pip install --user --no-cache-dir -r requirements.lock

# Stage 2: Runtime
FROM python:3.11-slim

# Runtime system libraries required by Docling (OpenCV, OpenMP)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for security
RUN useradd -m -u 1000 raguser

WORKDIR /app

# Copy Python packages from builder
COPY --from=builder /root/.local /home/raguser/.local

# Copy application code
COPY --chown=raguser:raguser . .

# Set environment variables
ENV PATH="/home/raguser/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# Switch to non-root user
USER raguser

# Expose MCP server port
EXPOSE 8005

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import socket; socket.create_connection(('127.0.0.1', 8005), timeout=5).close()" || exit 1

# Default command: start the unified MCP server
CMD ["python", "start_servers.py"]
