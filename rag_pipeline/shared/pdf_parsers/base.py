"""
Abstract base for PDF parsers and shared data types.

DocElement and deep_clean live here so all parser implementations
import from a single, provider-neutral location.
"""

from __future__ import annotations

import html
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def deep_clean(text: str) -> str:
    """Return a normalised, display-ready version of a raw chunk string.

    1. Unescape HTML entities
    2. Strip HTML tags
    3. Remove Markdown table syntax while preserving cell content
    4. Collapse all whitespace to single space
    5. Strip leading/trailing whitespace
    """
    text = html.unescape(text)
    text = re.sub(r'<[^>]*>', '', text)
    text = re.sub(r'(?m)^[\s|:*-]{3,}$', ' ', text)
    text = re.sub(r'\|', ' ', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


@dataclass
class DocElement:
    text: str
    element_type: str  # "text"|"table"|"list_item"|"footnote"|"caption"|"heading"|"picture"|"formula"|"code"
    page_number: int | None = None
    section_heading: str | None = None
    is_standalone_table: bool = False
    is_image_table: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
    cleaned_text: str = ""  # deep_clean(text) — used for embeddings and display


class PDFParser(ABC):
    """Abstract base class for PDF-to-DocElement parsers."""

    @abstractmethod
    def parse(
        self,
        path: Path,
        max_tokens: int = 1000,
        overlap_tokens: int = 100,
        min_tokens: int = 20,
    ) -> list[DocElement]: ...


def get_parser(strategy: str | None = None) -> PDFParser:
    """Instantiate the configured parser.

    Priority: explicit argument → per-run ContextVar override → config default.
    """
    from shared.run_config import resolve
    from config import PDF_PARSER_STRATEGY

    chosen = strategy or resolve("pdf_parser_strategy", PDF_PARSER_STRATEGY)

    if chosen == "pypdf":
        from shared.pdf_parsers.pypdf_parser import PyPDFParser
        return PyPDFParser()
    if chosen == "llm":
        from shared.pdf_parsers.llm_parser import LLMParser
        return LLMParser()
    from shared.pdf_parsers.docling_parser import DoclingParser
    return DoclingParser()
