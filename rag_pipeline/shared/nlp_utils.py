from __future__ import annotations
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from shared.exceptions import LLMParsingError


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f]")
_JSON_DECODER = json.JSONDecoder()


def _error_label(caller: str) -> str:
    return f"{caller} " if caller else ""


def parse_llm_json(raw: str, caller: str = "", unwrap_array: bool = False):
    """Parse an LLM response into a Python object, tolerating fences and prose.

    Args:
        raw:          Raw string returned by the LLM (possibly fenced in ```json ... ```).
        caller:       Optional label used in error messages.
        unwrap_array: If True and the parsed JSON is an envelope dict like
                      ``{"criteria": [{...}, ...]}``, unwrap to that inner list.
                      Plain scalar lists (e.g. ``{"fact_ids": [1, 2]}``) are not
                      envelopes; a dict without any list-of-dicts value is wrapped
                      as ``[parsed]``.

    Raises:
        LLMParsingError: If ``raw`` is empty or contains no parseable JSON.
    """
    text = (raw or "").strip()
    if not text:
        raise LLMParsingError(f"{_error_label(caller)}LLM returned an empty response")

    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    text = _CONTROL_CHARS_RE.sub(" ", text)

    parsed = _extract_first_json(text, caller)

    if unwrap_array and isinstance(parsed, dict):
        parsed = _unwrap_envelope(parsed)

    return parsed


def _unwrap_envelope(obj: dict):
    """Return the first list-of-dicts value in *obj*, or ``[obj]`` if none found."""
    for value in obj.values():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            return value
    return [obj]


def _extract_first_json(text: str, caller: str = ""):
    """Return the first valid JSON value found in *text*.

    Scans for the first '[' or '{' and uses raw_decode so trailing prose
    doesn't break parsing. Falls back to a full json.loads for plain scalars.
    """
    for i, ch in enumerate(text):
        if ch in "[{":
            try:
                obj, _ = _JSON_DECODER.raw_decode(text[i:])
                return obj
            except json.JSONDecodeError:
                continue
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMParsingError(
            f"{_error_label(caller)}Failed to parse LLM JSON: {exc}"
        ) from exc


# Matches: FAKT 3 / FAKT3 / [FAKT 3] / [FAKT3]
_FAKT_RE = re.compile(r"\[?FAKT\s*(\d+)\]?", re.IGNORECASE)


def replace_fakt_refs(text: str, fact_map: dict[int, str]) -> str:
    """Replace FAKT-N references in *text* with the corresponding chunk_id.

    If the index is not in *fact_map* (e.g. the LLM hallucinated an
    out-of-range number) the original match is left unchanged.
    """
    def _sub(m: re.Match) -> str:
        idx = int(m.group(1))
        cid = fact_map.get(idx)
        return f"Chunk {cid}" if cid else m.group(0)

    return _FAKT_RE.sub(_sub, text)


def scrub_fakt_refs(row: dict, fact_map: dict[int, str]) -> dict:
    """Apply :func:`replace_fakt_refs` to every string field in *row* in-place."""
    for key, value in row.items():
        if isinstance(value, str):
            row[key] = replace_fakt_refs(value, fact_map)
    return row


# Matches parenthesised and bare Chunk references produced by scrub_fakt_refs:
#   (Chunk abc123)  /  (Chunk abc, Chunk def)  /  gemäss Chunk abc  /  Chunk abc
_CHUNK_REF_RE = re.compile(
    r"\s*(?:"
    r"\((?:(?:gemäss\s+)?Chunk\s+\w+)(?:,\s*(?:gemäss\s+)?Chunk\s+\w+)*\)"
    r"|gemäss\s+Chunk\s+\w+"
    r"|Chunk\s+\w+"
    r")",
    re.IGNORECASE,
)


def strip_chunk_refs(row: dict) -> dict:
    """Return a shallow copy of *row* with all Chunk references removed from string fields."""
    return {
        k: _CHUNK_REF_RE.sub("", v).strip() if isinstance(v, str) else v
        for k, v in row.items()
    }
