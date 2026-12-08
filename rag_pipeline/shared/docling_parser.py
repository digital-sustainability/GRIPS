"""Backward-compatibility shim. Import from shared.pdf_parsers instead."""

from shared.pdf_parsers.base import DocElement, deep_clean
from shared.pdf_parsers.docling_parser import DoclingParser


def parse_pdf_to_chunks(path, max_tokens=1000, overlap_tokens=100, min_tokens=20):
    return DoclingParser().parse(path, max_tokens=max_tokens, overlap_tokens=overlap_tokens, min_tokens=min_tokens)


__all__ = ["DocElement", "deep_clean", "parse_pdf_to_chunks"]
