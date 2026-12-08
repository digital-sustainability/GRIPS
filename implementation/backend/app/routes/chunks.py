from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup, NavigableString, Tag
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, Response
import requests as _requests

from app.dependencies import get_current_user_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chunks"])

_SKIP_TAGS = {"script", "style", "mark", "noscript", "head"}


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _find_and_highlight(soup: BeautifulSoup, container: Tag, search_text: str) -> bool:
    """Find search_text across text nodes (handles node boundaries) and highlight the first match.

    Chunk text often spans multiple DOM nodes (e.g. text split by <b>, <a>, etc.).
    This function concatenates all leaf text nodes, finds the match position in the
    joined string, then injects a <mark> into whichever node contains the match start.
    """
    if not search_text:
        return False

    # Collect all leaf text nodes, skipping excluded tag subtrees
    text_nodes: list[NavigableString] = []

    def _collect(node) -> None:
        if isinstance(node, NavigableString):
            if node.parent and node.parent.name not in _SKIP_TAGS:
                text_nodes.append(node)
        elif isinstance(node, Tag) and node.name not in _SKIP_TAGS:
            for child in list(node.children):
                _collect(child)

    _collect(container)
    if not text_nodes:
        return False

    # Build concatenated normalized string, tracking each node's slice
    # offsets: (seg_start, seg_end, node, normalized_text)
    offsets: list[tuple[int, int, NavigableString, str]] = []
    buf: list[str] = []
    pos = 0
    for node in text_nodes:
        norm = re.sub(r"\s+", " ", str(node))
        offsets.append((pos, pos + len(norm), node, norm))
        buf.append(norm)
        pos += len(norm)

    full = "".join(buf)
    match_start = full.lower().find(search_text.lower())
    if match_start == -1:
        return False

    # Inject <mark> into the first node that contains the match start
    for seg_start, seg_end, node, norm in offsets:
        if seg_end <= match_start:
            continue
        if seg_start > match_start:
            break
        local_start = match_start - seg_start
        local_end = min(match_start + len(search_text) - seg_start, len(norm))
        before = norm[:local_start]
        matched = norm[local_start:local_end]
        after = norm[local_end:]
        if not matched.strip():
            # Match starts in a whitespace-only node; skip to next
            continue
        mark_tag = soup.new_tag("mark", **{"class": "chunk-highlight"})
        mark_tag.string = matched
        node.replace_with(mark_tag)
        if before:
            mark_tag.insert_before(NavigableString(before))
        if after:
            mark_tag.insert_after(NavigableString(after))
        return True

    return False


@router.get("/chunks/{chunk_id}")
def get_chunk_metadata(chunk_id: str, _uid: int = Depends(get_current_user_id)) -> dict:
    """Proxy chunk metadata (bbox, page, source) from the RAG pipeline."""
    try:
        from app.config import settings
        resp = _requests.get(f"{settings.RAG_PIPELINE_URL}/chunks/{chunk_id}", timeout=10)
        resp.raise_for_status()
        return resp.json()
    except _requests.exceptions.HTTPError as e:
        return JSONResponse(status_code=e.response.status_code, content={"status": "error", "message": str(e)})
    except Exception as e:
        logger.error(f"Chunk metadata fetch failed for {chunk_id}: {e}")
        return JSONResponse(status_code=502, content={"status": "error", "message": f"RAG pipeline error: {e}"})


@router.get("/chunks/{chunk_id}/image")
def get_chunk_image(chunk_id: str, _uid: int = Depends(get_current_user_id)) -> Response:
    """Proxy the table screenshot PNG for an image-table chunk."""
    try:
        from app.config import settings
        resp = _requests.get(f"{settings.RAG_PIPELINE_URL}/chunks/{chunk_id}/image", timeout=15)
        if resp.status_code != 200:
            return JSONResponse(status_code=resp.status_code, content={"status": "error", "message": "Image not found"})
        return Response(content=resp.content, media_type="image/png")
    except Exception as e:
        logger.error(f"Image fetch failed for chunk {chunk_id}: {e}")
        return JSONResponse(status_code=502, content={"status": "error", "message": f"RAG pipeline error: {e}"})


@router.get("/chunks/{chunk_id}/pdf")
def get_chunk_pdf(chunk_id: str, _uid: int = Depends(get_current_user_id)) -> Response:
    """Proxy the source PDF for a chunk from the RAG pipeline."""
    try:
        from app.config import settings
        resp = _requests.get(f"{settings.RAG_PIPELINE_URL}/chunks/{chunk_id}/pdf", timeout=30)
        if resp.status_code != 200:
            return JSONResponse(status_code=resp.status_code, content={"status": "error", "message": "PDF not found"})
        cd = resp.headers.get("content-disposition", "")
        filename = cd.split("filename=")[-1].strip('"') if "filename=" in cd else "document.pdf"
        return Response(
            content=resp.content,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )
    except Exception as e:
        logger.error(f"PDF fetch failed for chunk {chunk_id}: {e}")
        return JSONResponse(status_code=502, content={"status": "error", "message": f"RAG pipeline error: {e}"})


@router.get("/chunks/{chunk_id}/web-preview")
def get_chunk_web_preview(chunk_id: str, _uid: int = Depends(get_current_user_id)) -> Response:
    """Fetch the source webpage for a web chunk, inject text highlights, and return modified HTML."""
    try:
        from app.config import settings

        # 1. Get chunk metadata from RAG pipeline
        meta_resp = _requests.get(f"{settings.RAG_PIPELINE_URL}/chunks/{chunk_id}", timeout=10)
        meta_resp.raise_for_status()
        meta = meta_resp.json()

        if meta.get("source_type") != "web":
            return JSONResponse(status_code=400, content={"status": "error", "message": "Not a web chunk"})

        url = meta.get("url")
        content = meta.get("content", "")

        if not url:
            return JSONResponse(status_code=400, content={"status": "error", "message": "No URL for this chunk"})

        # 2. Validate URL scheme (SSRF protection — only http/https)
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return JSONResponse(status_code=400, content={"status": "error", "message": "Invalid URL scheme"})

        # 3. Fetch the page, capped at 5 MB
        page_resp = _requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0 (compatible; ChunkPreview/1.0)"},
            allow_redirects=True,
            stream=True,
        )
        page_resp.raise_for_status()
        raw_chunks: list[bytes] = []
        total = 0
        for chunk in page_resp.iter_content(chunk_size=65536):
            total += len(chunk)
            raw_chunks.append(chunk)
            if total > 5 * 1024 * 1024:
                break
        raw_html = b"".join(raw_chunks)

        encoding = page_resp.encoding or "utf-8"
        try:
            html_text = raw_html.decode(encoding, errors="replace")
        except Exception:
            html_text = raw_html.decode("utf-8", errors="replace")

        # 4. Parse HTML
        soup = BeautifulSoup(html_text, "html.parser")

        # 5. Add <base> tag so relative URLs resolve correctly
        head = soup.find("head")
        if head is None:
            head = soup.new_tag("head")
            html_tag = soup.find("html")
            if html_tag:
                html_tag.insert(0, head)
            else:
                soup.insert(0, head)
        for existing_base in soup.find_all("base"):
            existing_base.decompose()
        head.insert(0, soup.new_tag("base", href=url))

        # 6. Strip all <script> tags (XSS protection)
        for script in soup.find_all("script"):
            script.decompose()

        # 6b. Block font loading via CSP meta tag — prevents CORS errors caused by
        # @font-face requests sent with Origin: null (sandbox without allow-same-origin)
        csp_tag = soup.new_tag("meta")
        csp_tag["http-equiv"] = "Content-Security-Policy"
        csp_tag["content"] = "font-src 'none'"
        head.append(csp_tag)

        # 7. Inject highlight CSS
        style_tag = soup.new_tag("style")
        style_tag.string = (
            ".chunk-highlight{"
            "background:rgba(255,235,59,0.5);"
            "outline:2px solid #f57c00;"
            "scroll-margin-top:20px;"
            "border-radius:2px;"
            "}"
        )
        head.append(style_tag)

        # 8. Highlight chunk text — try progressively shorter anchors for robustness
        highlighted = False
        body = soup.find("body")
        if body and content:
            words = _normalize_ws(content).split()
            # Try first 8 words, then skip the first 4 and try words 4–12
            # (the very start of a chunk can be a heading that also appears in nav/title)
            candidates = []
            if len(words) >= 5:
                candidates.append(" ".join(words[:8]))
            if len(words) >= 12:
                candidates.append(" ".join(words[4:12]))
            for candidate in candidates:
                highlighted = _find_and_highlight(soup, body, candidate)
                if highlighted:
                    break

        # 9. Inject auto-scroll-to-highlight script (safe — no external input)
        scroll_script = soup.new_tag("script")
        scroll_script.string = (
            "(function(){"
            "var el=document.querySelector('.chunk-highlight');"
            "if(el)el.scrollIntoView({behavior:'smooth',block:'center'});"
            "})();"
        )
        (body or soup).append(scroll_script)

        # 10. Return modified HTML; signal via header if highlight was not found
        extra_headers = {} if highlighted else {"X-Chunk-Highlighted": "false"}
        return Response(
            content=str(soup),
            media_type="text/html; charset=utf-8",
            headers=extra_headers,
        )

    except _requests.exceptions.Timeout:
        return JSONResponse(status_code=504, content={"status": "error", "message": "Page fetch timed out"})
    except _requests.exceptions.HTTPError as e:
        return JSONResponse(
            status_code=502,
            content={"status": "error", "message": f"Could not fetch page: HTTP {e.response.status_code}"},
        )
    except Exception as e:
        logger.error(f"Web preview failed for chunk {chunk_id}: {e}")
        return JSONResponse(status_code=502, content={"status": "error", "message": f"Web preview error: {e}"})
