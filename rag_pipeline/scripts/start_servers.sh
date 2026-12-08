#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────
# Start all four MCP servers in the background.
# Run from the rag_pipeline/ project root:
#   bash scripts/start_servers.sh
# ─────────────────────────────────────────────────────────

set -e

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "Starting MCP servers from: $PROJECT_ROOT"
echo ""

python -m mcp_servers.pdf_rag.server &
PIDS[0]=$!
echo "[✓] pdf-rag        PID=${PIDS[0]}  port=8002"

python -m mcp_servers.websearch.server &
PIDS[1]=$!
echo "[✓] websearch      PID=${PIDS[1]}  port=8003"

python -m mcp_servers.checker.server &
PIDS[2]=$!
echo "[✓] checker        PID=${PIDS[2]}  port=8004"

echo ""
echo "All servers running. Press Ctrl+C to stop."
echo "Then start the API: uvicorn main:app --reload --port 8000"
echo ""

trap "echo 'Stopping servers...'; kill ${PIDS[*]} 2>/dev/null; exit 0" INT TERM

wait
