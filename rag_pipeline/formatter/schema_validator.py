"""
Deterministic schema validator for the output Excel file.

Checks column presence, types, and basic constraints without any LLM involvement.
The FormatChecker in the architecture diagram maps to this module.
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))

import pandas as pd
from formatter.excel_formatter import COLUMNS

REQUIRED_COLUMNS = set(COLUMNS)


def validate_schema(filepath: str) -> tuple[bool, list[str]]:
    """
    Validate that the Excel file matches the expected schema.

    Returns:
        (valid: bool, errors: list[str])
    """
    errors: list[str] = []
    path = Path(filepath)

    if not path.exists():
        return False, [f"File not found: {filepath}"]

    try:
        df = pd.read_excel(filepath, sheet_name="Verified Statements")
    except Exception as e:
        return False, [f"Failed to read Excel: {e}"]

    # Column presence check
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        errors.append(f"Missing columns: {sorted(missing)}")

    extra = set(df.columns) - REQUIRED_COLUMNS
    if extra:
        errors.append(f"Unexpected columns: {sorted(extra)}")

    if errors:
        return False, errors

    # Non-empty check
    if df.empty:
        errors.append("Output file has no data rows")
        return False, errors

    # Type checks
    if (
        not pd.api.types.is_bool_dtype(df["Verified"])
        and not df["Verified"].isin([True, False, 0, 1]).all()
    ):
        errors.append("'Verified' column contains non-boolean values")

    if not pd.to_numeric(df["Confidence"], errors="coerce").notna().all():
        errors.append("'Confidence' column contains non-numeric values")

    return len(errors) == 0, errors
