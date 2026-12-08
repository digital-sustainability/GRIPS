"""
LLM-based PDF parser.

Sends the full PDF as a base64 document block to an LLM via OpenRouter
and asks it to transcribe/OCR the content as structured Markdown. The returned
text is then split into token-bounded chunks via the standard tiktoken chunker.
"""

from __future__ import annotations

import base64
from pathlib import Path

from shared.logging_config import get_logger
from shared.pdf_parsers.base import PDFParser, DocElement, deep_clean

logger = get_logger("llm-parser")

DEFAULT_PROMPT = """You are an OCR engine. Your only job is to copy the text from this PDF verbatim — every word, every sentence, every table, every heading — in the exact order it appears. Do NOT summarize, paraphrase, interpret, or omit anything. Do NOT add commentary, introductions, or section labels that are not in the original. If a sentence appears in the PDF, it must appear in your output word for word.

Additional formatting rules:
- Preserve the original language exactly. Do not translate or correct spelling.
- Convert mathematical expressions to LaTeX: inline math as $x$, display math as $$x$$.
- Preserve document structure using Markdown (headings, lists, paragraphs).
- Reproduce tables using HTML (<table>, <tr>, <th>, <td>).
- Output the transcribed text only — no filler, no preamble."""

_MAX_PDF_MB = 20.0


class LLMParser(PDFParser):
    """Sends the full PDF to an LLM for OCR-style transcription, then chunks the output."""

    def parse(
        self,
        path: Path,
        max_tokens: int = 10000,
        overlap_tokens: int = 100,
        min_tokens: int = 20,
    ) -> list[DocElement]:
        from config import PDF_PARSER_LLM_MODEL, PDF_PARSER_LLM_MAX_TOKENS, TOKENIZER_ENCODING
        from shared.chunker import chunk_text

        size_mb = path.stat().st_size / (1024 * 1024)
        if size_mb > _MAX_PDF_MB:
            logger.warning(
                "PDF '%s' is %.1f MB — exceeds %.0f MB; LLM ingestion may fail or be truncated",
                path.name, size_mb, _MAX_PDF_MB,
            )

        pdf_b64 = base64.b64encode(path.read_bytes()).decode()
        markdown = self._openrouter_pdf(PDF_PARSER_LLM_MODEL, pdf_b64, DEFAULT_PROMPT, PDF_PARSER_LLM_MAX_TOKENS)

        chunks = chunk_text(markdown, max_tokens, overlap_tokens, TOKENIZER_ENCODING)
        elements: list[DocElement] = [
            DocElement(
                text=chunk,
                element_type="text",
                metadata={"parser": "llm"},
                cleaned_text=deep_clean(chunk),
            )
            for chunk in chunks
            if chunk.strip()
        ]

        if min_tokens > 0:
            import tiktoken
            enc = tiktoken.get_encoding(TOKENIZER_ENCODING)
            elements = [el for el in elements if len(enc.encode(el.text, disallowed_special=())) >= min_tokens]

        logger.info("LLM-parsed '%s' → %d elements", path.name, len(elements))
        return elements

    def _openrouter_pdf(self, model: str, pdf_b64: str, prompt: str, max_tokens: int) -> str:
        # Use OpenRouter's unified "file" content block — OpenRouter translates it to
        # the appropriate provider-native format (Anthropic document block, Gemini
        # inlineData, etc.) so this works with any vision-capable model on OpenRouter.
        import httpx
        from config import OPENROUTER_API_KEY
        from shared.llm_client import _accumulate

        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "file",
                        "file": {
                            "filename": "document.pdf",
                            "file_data": f"data:application/pdf;base64,{pdf_b64}",
                        },
                    },
                ],
            }],
        }
        resp = httpx.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=300.0,
        )
        if not resp.is_success:
            raise httpx.HTTPStatusError(
                f"{resp.status_code}: {resp.text}",
                request=resp.request,
                response=resp,
            )
        data = resp.json()
        usage = data.get("usage", {})
        if usage:
            _accumulate(model, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
        return data["choices"][0]["message"]["content"]
