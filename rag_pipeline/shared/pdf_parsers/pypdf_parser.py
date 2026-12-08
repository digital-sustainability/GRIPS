"""
Lightweight pypdf + tiktoken PDF parser.

No ML models required. Useful as a fast fallback or when docling is unavailable.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from shared.logging_config import get_logger
from shared.pdf_parsers.base import PDFParser, DocElement, deep_clean

logger = get_logger("pypdf-parser")


class PyPDFParser(PDFParser):
    """pypdf page-text extractor with tiktoken chunking."""

    def parse(
        self,
        path: Path,
        max_tokens: int = 1000,
        overlap_tokens: int = 100,
        min_tokens: int = 20,
    ) -> list[DocElement]:
        from pypdf import PdfReader
        from shared.chunker import chunk_text
        from config import TOKENIZER_ENCODING

        reader: Any = PdfReader(str(path))
        elements: list[DocElement] = []

        for page_num, page in enumerate(reader.pages, 1):
            text: str = page.extract_text() or ""
            if not text.strip():
                continue
            for chunk in chunk_text(text, max_tokens, overlap_tokens, TOKENIZER_ENCODING):
                elements.append(DocElement(
                    text=chunk,
                    element_type="text",
                    page_number=page_num,
                    cleaned_text=deep_clean(chunk),
                ))

        if min_tokens > 0:
            import tiktoken
            enc = tiktoken.get_encoding(TOKENIZER_ENCODING)
            elements = [el for el in elements if len(enc.encode(el.text, disallowed_special=())) >= min_tokens]

        logger.info("pypdf parsed '%s' → %d elements", path.name, len(elements))
        return elements
