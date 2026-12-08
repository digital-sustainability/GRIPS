"""
Docling-based PDF parser with pypdf fallback.

Uses Docling's HybridChunker for structure-aware, token-bounded chunking.
Falls back to pypdf + tiktoken on Docling failure.

Table handling:
  - Simple tables: extracted as standalone DocElement (is_standalone_table=True).
  - Complex tables (merged cells or >30 cells): exported as PNG image
    (is_image_table=True, metadata["image_path"] set) for multimodal retrieval.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from shared.logging_config import get_logger
from shared.tracing import traced, set_retrieval_documents
from shared.pdf_parsers.base import PDFParser, DocElement, deep_clean

logger = get_logger("docling-parser")

# Module-level cached converter — avoids reloading model weights on every PDF call.
_converter: Any = None

_TABLE_IMAGES_DIR = Path(__file__).parent.parent.parent / "data" / "table_images"
_COMPLEX_CELL_THRESHOLD = 30


# ── Converter (lazy, cached) ───────────────────────────────────────────────────


def _detect_device() -> str:
    try:
        import torch
        if torch.backends.mps.is_available():
            return "mps"
        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


def _get_converter() -> Any:
    global _converter
    if _converter is None:
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.datamodel.pipeline_options import PdfPipelineOptions, AcceleratorOptions, AcceleratorDevice
        from docling.datamodel.base_models import InputFormat

        device_str = _detect_device()
        device = AcceleratorDevice(device_str)

        pipeline_options = PdfPipelineOptions()
        pipeline_options.do_ocr = False
        pipeline_options.do_table_structure = True
        pipeline_options.generate_page_images = True
        pipeline_options.accelerator_options = AcceleratorOptions(device=device)

        _converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
        )
        logger.info("Docling DocumentConverter initialised (device=%s)", device_str)
    return _converter


# ── DoclingParser ──────────────────────────────────────────────────────────────


class DoclingParser(PDFParser):
    """Structure-aware Docling parser with automatic pypdf fallback."""

    @traced(
        lambda ba: f"pdf.parse:{Path(ba['path']).name}",
        kind="RETRIEVER",
        tracer="docling-parser",
        input=lambda ba: str(ba["path"]),
        arg_attrs={
            "pdf.max_tokens": "max_tokens",
            "pdf.overlap_tokens": "overlap_tokens",
            "pdf.min_tokens": "min_tokens",
        },
    )
    def parse(
        self,
        path: Path,
        max_tokens: int = 1000,
        overlap_tokens: int = 100,
        min_tokens: int = 20,
        *,
        __span__=None,
    ) -> list[DocElement]:
        used_fallback = False
        try:
            elements = _docling_chunks(path, max_tokens, overlap_tokens, min_tokens)
            logger.info("Docling chunked '%s' → %d elements", path.name, len(elements))
        except Exception as exc:
            logger.warning(
                "Docling failed for '%s' (%s) — falling back to pypdf+tiktoken", path.name, exc
            )
            elements = _pypdf_chunks(path, max_tokens, overlap_tokens)
            used_fallback = True

        if __span__ is not None:
            by_type: dict[str, int] = {}
            standalone_tables = image_tables = 0
            for el in elements:
                by_type[el.element_type] = by_type.get(el.element_type, 0) + 1
                if el.is_standalone_table:
                    standalone_tables += 1
                if el.is_image_table:
                    image_tables += 1

            __span__.set_attribute("pdf.filename", path.name)
            __span__.set_attribute("pdf.chunk_count", len(elements))
            __span__.set_attribute("pdf.used_fallback", used_fallback)
            __span__.set_attribute("pdf.standalone_tables", standalone_tables)
            __span__.set_attribute("pdf.image_tables", image_tables)
            for etype, count in by_type.items():
                __span__.set_attribute(f"pdf.chunks_by_type.{etype}", count)

            set_retrieval_documents(
                __span__,
                elements,
                content_fn=lambda el: el.cleaned_text or el.text,
                id_fn=lambda el: f"p{el.page_number}:{el.element_type}",
                max_docs=20,
                max_content=300,
            )

        return elements


# ── Docling helpers ────────────────────────────────────────────────────────────


def _get_page_no(item: Any) -> int | None:
    prov = getattr(item, "prov", None)
    if prov:
        return getattr(prov[0], "page_no", None)
    return None


def _get_bbox_normalized(item: Any, doc: Any) -> dict | None:
    prov = getattr(item, "prov", None)
    if not prov:
        return None
    p = prov[0]
    raw = getattr(p, "bbox", None)
    page_no = getattr(p, "page_no", None)
    if raw is None or page_no is None:
        return None
    pages = getattr(doc, "pages", {})
    page = pages.get(page_no)
    if page is None:
        return None
    size = getattr(page, "size", None)
    if size is None:
        return None
    pw = getattr(size, "width", None)
    ph = getattr(size, "height", None)
    if not pw or not ph:
        return None
    return {"x0": raw.l / pw, "y0": raw.b / ph, "x1": raw.r / pw, "y1": raw.t / ph}


def _heading_from_chunk(chunk: Any) -> str | None:
    headings: list[Any] = getattr(chunk.meta, "headings", None) or []
    if not headings:
        return None
    last = headings[-1]
    return last if isinstance(last, str) else (last.text if hasattr(last, "text") else str(last))


_LABEL_TO_ELEMENT_TYPE: dict[str, str] = {
    "list_item": "list_item",
    "footnote": "footnote",
    "caption": "caption",
    "section_header": "heading",
    "title": "heading",
    "table": "table",
    "picture": "picture",
    "formula": "formula",
    "code": "code",
    "text": "text",
    "paragraph": "text",
}


def _element_type_from_chunk(chunk: Any) -> str:
    for item in getattr(chunk.meta, "doc_items", []):
        label_str = str(getattr(item, "label", "")).lower()
        et = _LABEL_TO_ELEMENT_TYPE.get(label_str)
        if et and et != "heading":
            return et
    return "text"


def _page_from_chunk(chunk: Any) -> int | None:
    for item in getattr(chunk.meta, "doc_items", []):
        page = _get_page_no(item)
        if page is not None:
            return page
    return None


def _merged_bbox_from_chunk(chunk: Any, doc: Any) -> dict | None:
    doc_items = getattr(chunk.meta, "doc_items", [])
    if not doc_items:
        return None

    anchor_page: int | None = None
    for item in doc_items:
        prov = getattr(item, "prov", None)
        if prov:
            anchor_page = getattr(prov[0], "page_no", None)
            if anchor_page is not None:
                break
    if anchor_page is None:
        return None

    x0s, y0s, x1s, y1s = [], [], [], []
    for item in doc_items:
        for p in getattr(item, "prov", []):
            if getattr(p, "page_no", None) != anchor_page:
                continue
            raw = getattr(p, "bbox", None)
            if raw is None:
                continue
            pages = getattr(doc, "pages", {})
            page = pages.get(anchor_page)
            if page is None:
                continue
            size = getattr(page, "size", None)
            if size is None:
                continue
            pw = getattr(size, "width", None)
            ph = getattr(size, "height", None)
            if not pw or not ph:
                continue
            x0s.append(raw.l / pw)
            y0s.append(raw.b / ph)
            x1s.append(raw.r / pw)
            y1s.append(raw.t / ph)

    if not x0s:
        return None
    return {"x0": min(x0s), "y0": min(y0s), "x1": max(x1s), "y1": max(y1s)}


def _is_complex_table(item: Any) -> bool:
    data = getattr(item, "data", None)
    if data is None:
        return False
    num_cells = getattr(data, "num_rows", 0) * getattr(data, "num_cols", 0)
    if num_cells > _COMPLEX_CELL_THRESHOLD:
        return True
    for cell in getattr(data, "table_cells", []):
        if getattr(cell, "row_span", 1) > 1 or getattr(cell, "col_span", 1) > 1:
            return True
    return False


def _save_table_image(item: Any, doc: Any, pdf_path: Path, table_idx: int) -> str | None:
    try:
        from shared.path_utils import to_relative
        img = item.get_image(doc)
        if img is None:
            return None
        _TABLE_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        img_path = _TABLE_IMAGES_DIR / f"{pdf_path.stem}_table_{table_idx}.png"
        img.save(str(img_path))
        return to_relative(img_path)
    except Exception as exc:
        logger.warning("Could not save table image for '%s' table %d: %s", pdf_path.name, table_idx, exc)
        return None


def _docling_chunks(
    path: Path,
    max_tokens: int,
    overlap_tokens: int,
    min_tokens: int = 20,
) -> list[DocElement]:
    from docling.chunking import HybridChunker
    from docling_core.transforms.chunker.tokenizer.openai import OpenAITokenizer
    from config import TOKENIZER_ENCODING
    import tiktoken

    enc: tiktoken.Encoding = tiktoken.get_encoding(TOKENIZER_ENCODING)
    tokenizer = OpenAITokenizer(tokenizer=enc, max_tokens=max_tokens)

    converter = _get_converter()
    result: Any = converter.convert(str(path))
    doc: Any = result.document

    chunker = HybridChunker(tokenizer=tokenizer, merge_peers=True)
    elements: list[DocElement] = []

    for chunk in chunker.chunk(doc):
        text: str = chunk.text
        if not text or not text.strip():
            continue
        chunk_bbox = _merged_bbox_from_chunk(chunk, doc)
        elements.append(DocElement(
            text=text,
            element_type=_element_type_from_chunk(chunk),
            page_number=_page_from_chunk(chunk),
            section_heading=_heading_from_chunk(chunk),
            metadata={"bbox": chunk_bbox} if chunk_bbox else {},
            cleaned_text=deep_clean(text),
        ))

    current_heading: str | None = None
    table_idx: int = 0
    for item, _level in doc.iterate_items():
        label_str: str = str(getattr(item, "label", "")).lower()

        if label_str in ("section_header", "title"):
            current_heading = getattr(item, "text", None) or current_heading
            continue

        if label_str != "table":
            continue

        table_idx += 1
        page_no = _get_page_no(item)
        table_bbox = _get_bbox_normalized(item, doc)

        if _is_complex_table(item):
            img_path = _save_table_image(item, doc, path, table_idx)
            try:
                md_text: str = item.export_to_markdown(doc)
            except Exception:
                md_text = f"[Complex table on page {page_no}]"

            _tbl_text = md_text or f"[Complex table on page {page_no}]"
            elements.append(DocElement(
                text=_tbl_text,
                element_type="table",
                page_number=page_no,
                section_heading=current_heading,
                is_standalone_table=True,
                is_image_table=True,
                metadata={
                    "table_page": page_no,
                    "table_idx": table_idx,
                    "image_path": img_path or "",
                    "bbox": table_bbox,
                },
                cleaned_text=deep_clean(_tbl_text),
            ))
            continue

        try:
            md_text = item.export_to_markdown(doc)
        except Exception:
            try:
                md_text = str(item.data)
            except Exception:
                md_text = getattr(item, "text", "") or ""

        if not md_text.strip():
            continue

        elements.append(DocElement(
            text=md_text,
            element_type="table",
            page_number=page_no,
            section_heading=current_heading,
            is_standalone_table=True,
            metadata={"table_page": page_no, "table_idx": table_idx, "bbox": table_bbox},
            cleaned_text=deep_clean(md_text),
        ))

    if min_tokens > 0:
        before = len(elements)
        elements = [el for el in elements if len(enc.encode(el.text, disallowed_special=())) >= min_tokens]
        dropped = before - len(elements)
        if dropped:
            logger.debug("Dropped %d chunks below %d-token minimum", dropped, min_tokens)

    return elements


# ── pypdf fallback ─────────────────────────────────────────────────────────────


def _pypdf_chunks(path: Path, max_tokens: int, overlap_tokens: int) -> list[DocElement]:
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

    return elements
