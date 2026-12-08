#!/usr/bin/env python3
"""
MCP Server startup script.

Starts the unified MCP server on port 8005.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config import MCP_PORT
from shared.embedder import warm_up
from shared.logging_config import get_logger

logger = get_logger("startup")

if __name__ == "__main__":
    print("\n" + "=" * 70)
    print(f"Starting Unified MCP Server (port {MCP_PORT})")
    print("=" * 70)
    print("Tools registered:")
    print("  - websearch_raw")
    print("  - websearch_with_synthesis")
    print("  - index_pdf")
    print("  - query_sector_rag")
    print("  - query_pdf_rag")
    print("  - verify_statement_pairs")
    print("=" * 70 + "\n")

    try:
        warm_up()  # pre-load embedding model before accepting requests
        from mcp_servers.server import mcp
        mcp.run(transport="streamable-http", host="0.0.0.0", port=MCP_PORT)
    except KeyboardInterrupt:
        logger.info("Shutdown requested")
        sys.exit(0)
