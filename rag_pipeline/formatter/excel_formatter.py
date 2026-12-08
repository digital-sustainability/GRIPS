"""
Deterministic Excel formatter — no LLM involved.

Converts verified VerificationResult pairs into a structured .xlsx file
using pandas + openpyxl. Schema is currently mocked; update COLUMNS and
_build_row() when the real schema is defined.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

from datetime import datetime, timezone
import pandas as pd
from config import OUTPUT_PATH
from shared.schemas import VerificationResult

# ── Mock schema — update these columns when the real schema is defined ────────
COLUMNS = [
    "Statement",
    "Source URL",
    "Source Type",
    "Confidence",
    "Verified",
    "Timestamp (UTC)",
]


def format_excel(
    verified_pairs: list[VerificationResult],
    run_dir: Path | None = None,
    retry: bool = False,
) -> str:
    """
    Write verified pairs to an .xlsx file and return the absolute file path.

    Args:
        verified_pairs: List of verified VerificationResult objects
        run_dir:        Directory to write into (defaults to OUTPUT_PATH)
        retry:          Suffix the filename with '_retry' to distinguish retries

    Returns:
        Absolute path to the written .xlsx file
    """
    rows = [_build_row(pair) for pair in verified_pairs]
    df = pd.DataFrame(rows, columns=COLUMNS)

    out_dir = run_dir if run_dir is not None else OUTPUT_PATH
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    suffix = "_retry" if retry else ""
    filename = f"output{suffix}.xlsx"
    filepath = str(out_dir / filename)

    with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Verified Statements", index=False)
        _autofit_columns(writer.sheets["Verified Statements"])

    return filepath


def _build_row(pair: VerificationResult) -> list:
    return [
        _sanitize_cell(pair.statement),
        _sanitize_cell(pair.url or "internal/pdf"),
        _infer_source_type(pair.url),
        round(pair.confidence or 0.0, 3),
        pair.statement_true,
        datetime.now(timezone.utc).isoformat(timespec="seconds"),
    ]


def _sanitize_cell(value: str) -> str:
    """Neutralize formula injection — openpyxl treats leading '=' as a live formula."""
    if value.startswith("="):
        return "'" + value
    return value


def _infer_source_type(url: str | None) -> str:
    if not url:
        return "internal/pdf"
    if url.startswith("mock://"):
        return "internal"
    return "web"


def _autofit_columns(ws) -> None:
    for col in ws.columns:
        max_len = max(
            (len(str(cell.value)) for cell in col if cell.value is not None),
            default=10,
        )
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 80)
