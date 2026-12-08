#!/bin/bash
# Launch three macOS Terminal windows/tabs for the rag_pipeline dev stack.
# Customize ENV_ACTIVATE to your virtualenv/conda activate script.

set -euo pipefail

REPO="/Users/niklasschmidt/code/thesis/code/testing playground/rag_pipeline"
ENV_ACTIVATE="${ENV_ACTIVATE:-/Users/niklasschmidt/code/envs/rag_pipeline/bin/activate}"

osascript <<EOF
tell application "Terminal"
    do script "cd \"$REPO\"; source \"$ENV_ACTIVATE\"; uvicorn main:app --reload --port 8000"
    do script "cd \"$REPO\"; source \"$ENV_ACTIVATE\"; python mcp_servers/server.py"
    do script "cd \"$REPO\"; source \"$ENV_ACTIVATE\"; python run.py"
end tell
EOF
