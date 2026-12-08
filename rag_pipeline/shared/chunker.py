"""
Tiktoken-based text chunker.

Replaces the inline word-count splitting used in the old retrievers.
Chunks are split on sentence boundaries where possible, respecting max_tokens.
"""

from __future__ import annotations

import re

import tiktoken

from config import MIN_CHUNK_CHARS


def _get_encoding(tokenizer_encoding: str) -> tiktoken.Encoding:
    try:
        return tiktoken.get_encoding(tokenizer_encoding)
    except Exception:
        return tiktoken.get_encoding("cl100k_base")


def chunk_text(
    text: str,
    max_tokens: int,
    overlap_tokens: int,
    tokenizer_encoding: str = "cl100k_base",
) -> list[str]:
    """Split text into token-bounded chunks with overlap.

    Tries to split on sentence boundaries (`. `, `! `, `? `) first.
    Falls back to hard token splits when a single sentence exceeds max_tokens.

    Returns only chunks with more than 50 characters of non-whitespace content.
    """
    if not text or not text.strip():
        return []

    enc = _get_encoding(tokenizer_encoding)

    # Split into sentences for soft boundary alignment
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())

    chunks: list[str] = []
    current_tokens: list[int] = []

    def _flush() -> None:
        if current_tokens:
            decoded = enc.decode(current_tokens)
            if len(decoded.strip()) > MIN_CHUNK_CHARS:
                chunks.append(decoded)

    for sentence in sentences:
        sentence_tokens = enc.encode(sentence)

        # If a single sentence is too long, hard-split it
        if len(sentence_tokens) > max_tokens:
            # Flush whatever we have first
            _flush()
            current_tokens = []

            for i in range(0, len(sentence_tokens), max_tokens - overlap_tokens):
                seg = sentence_tokens[i : i + max_tokens]
                decoded = enc.decode(seg)
                if len(decoded.strip()) > MIN_CHUNK_CHARS:
                    chunks.append(decoded)
            continue

        # Would adding this sentence overflow the chunk?
        if len(current_tokens) + len(sentence_tokens) > max_tokens:
            _flush()
            # Start new chunk with overlap from end of previous
            if overlap_tokens > 0 and current_tokens:
                current_tokens = current_tokens[-overlap_tokens:]
            else:
                current_tokens = []

        current_tokens.extend(sentence_tokens)

    _flush()
    return chunks
