"""
Run the RAG pipeline.

Edit PROMPT below for quick debugging, or it will be read from input/prompt.txt.
Add PDF paths to DOCLIST to include user-uploaded documents.
"""

import json
import sys
from pathlib import Path

import httpx

# ── Config ────────────────────────────────────────────────────────────────────

API_URL = "http://localhost:8000/run-pipeline"

PROMPT_FILE = Path(__file__).parent / "input" / "prompt.txt"

# Override prompt here for quick debugging (set to "" to use prompt.txt)
PROMPT = "Was sind die Nachhaltigkeitskriterien für die nachhaltige Beschaffung bei der Ernährung, die in öffentlichen Ausschreibungen für die Schweiz berücksichtigt werden sollten. Der Fokus sollte auf Schweizer Quellen liegen?"

DOCLIST: list[str] = []

# Sector to filter internal RAG documents (set to None to search all sectors)
# Valid values: "baugewerbe", "it", "gesundheitswesen", "transport", "bildung",
#               "textil", "moebel", "ernaehrung", "andere"
SECTOR: str | None = 'ernaehrung'

# ── Run ───────────────────────────────────────────────────────────────────────


def main() -> None:
    prompt = PROMPT.strip() or PROMPT_FILE.read_text(encoding="utf-8").strip()
    if not prompt:
        print(
            "ERROR: prompt is empty. Edit input/prompt.txt or set PROMPT in this file."
        )
        sys.exit(1)

    payload = {"prompt": prompt, "doclist": DOCLIST, "analysis_id": 1}
    if SECTOR:
        payload["sector"] = SECTOR

    print(f"Sending request to {API_URL}")
    print(f"Prompt : {prompt[:120]}{'...' if len(prompt) > 120 else ''}")
    print(f"Doclist: {DOCLIST or '(none)'}")
    print(f"Sector : {SECTOR or 'andere'}")
    print()

    try:
        response = httpx.post(API_URL, json=payload, timeout=12000)
        response.raise_for_status()
    except httpx.ConnectError:
        print(f"ERROR: Could not connect to {API_URL}. Is the FastAPI server running?")
        print("  Run: uvicorn main:app --reload --port 8000  (from rag_pipeline/)")
        sys.exit(1)
    except httpx.HTTPStatusError as e:
        print(f"ERROR: HTTP {e.response.status_code}")
        print(e.response.text)
        sys.exit(1)

    data = response.json()
    print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
