from __future__ import annotations

from pathlib import Path

from config import PROJECT_ROOT


def to_relative(abs_path: "str | Path") -> str:
    """Strip PROJECT_ROOT prefix and return a repo-root-relative path string."""
    try:
        return str(Path(abs_path).relative_to(PROJECT_ROOT))
    except ValueError:
        # Fallback: locate a known data-directory marker in the path string
        s = str(abs_path)
        for marker in ("data/sector_documents", "data/user_uploads", "data/table_images", "data/outputs"):
            idx = s.find(marker)
            if idx != -1:
                return s[idx:]
        return s  # return as-is if no known marker found


def to_absolute(rel_path: "str | Path") -> Path:
    """Resolve a repo-root-relative path to an absolute Path.

    If *rel_path* is already absolute it is returned unchanged.
    """
    p = Path(rel_path)
    if p.is_absolute():
        return p
    return PROJECT_ROOT / p
