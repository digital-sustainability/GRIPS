from __future__ import annotations

import logging
import re
from typing import Any

import requests

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"\b\w+\b")


def compute_chunk_stats(rows: list[Any]) -> dict:
    all_ids = []
    per_row_counts = []
    for row in rows:
        ids = row.chunk_ids if isinstance(row.chunk_ids, list) else []
        all_ids.extend(ids)
        per_row_counts.append(len(ids))
    n = len(per_row_counts)
    unique_count = len(set(all_ids))
    total_refs = sum(per_row_counts)
    avg = round(total_refs / n, 2) if n else 0
    # Ratio of unique chunks to total chunk references — 1.0 means every reference is distinct,
    # low values mean the same chunks are reused heavily across criteria
    diversity = round(unique_count / total_refs, 3) if total_refs else 0
    return {"uniqueChunkCount": unique_count, "avgChunksPerCriterion": avg, "chunkDiversity": diversity}


_LENGTH_FIELDS = [
    ("handlungsfeld", "handlungsfeld"),
    ("ausschreibungskriterium", "ausschreibungskriterium"),
    ("ambitionsniveauBasis", "ambitionsniveau_basis"),
    ("ambitionsniveauGutePraxis", "ambitionsniveau_gute_praxis"),
    ("ambitionsniveauVorbild", "ambitionsniveau_vorbild"),
]


def compute_length_stats(rows: list[Any]) -> dict:
    buckets: dict[str, list[int]] = {key: [] for key, _ in _LENGTH_FIELDS}
    for row in rows:
        for key, attr in _LENGTH_FIELDS:
            val = getattr(row, attr, None)
            if isinstance(val, str):
                buckets[key].append(len(val))
    result = {}
    for key, _ in _LENGTH_FIELDS:
        lengths = buckets[key]
        if lengths:
            result[key] = {"avg": round(sum(lengths) / len(lengths), 1), "min": min(lengths), "max": max(lengths)}
        else:
            result[key] = {"avg": 0, "min": 0, "max": 0}
    return result


def _tokenize(text: str | None) -> list[str]:
    if not isinstance(text, str):
        return []
    return _TOKEN_RE.findall(text.lower())


def _ttr(tokens: list[str]) -> float:
    if not tokens:
        return 0.0
    return round(len(set(tokens)) / len(tokens), 3)


def compute_ttr_stats(rows: list[Any]) -> dict:
    field_tokens: dict[str, list[str]] = {key: [] for key, _ in _LENGTH_FIELDS}
    row_differentiation_ttrs: list[float] = []

    for row in rows:
        for key, attr in _LENGTH_FIELDS:
            field_tokens[key].extend(_tokenize(getattr(row, attr, None)))

        # Cross-level differentiation: how distinct is the vocabulary across the three ambition levels
        combined = (
            _tokenize(getattr(row, "ambitionsniveau_basis", None))
            + _tokenize(getattr(row, "ambitionsniveau_gute_praxis", None))
            + _tokenize(getattr(row, "ambitionsniveau_vorbild", None))
        )
        if combined:
            row_differentiation_ttrs.append(_ttr(combined))

    field_ttr = {key: _ttr(tokens) for key, tokens in field_tokens.items()}
    avg_differentiation = (
        round(sum(row_differentiation_ttrs) / len(row_differentiation_ttrs), 3)
        if row_differentiation_ttrs else 0.0
    )

    return {"fieldTTR": field_ttr, "avgAmbitionDifferentiation": avg_differentiation}


def compute_jaccard_overlap(rows: list[Any], threshold: float = 0.50) -> dict:
    items = []
    for row in rows:
        tokens = set(_tokenize(getattr(row, "ausschreibungskriterium", None)))
        label = (
            f"{row.handlungsfeld_id}.{row.kriterium_id}"
            if getattr(row, "kriterium_id", None)
            else getattr(row, "handlungsfeld_id", None) or str(getattr(row, "id", "?"))
        )
        items.append({"label": label, "tokens": tokens})

    flagged = []
    all_scores = []

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i]["tokens"], items[j]["tokens"]
            union = a | b
            if not union:
                continue
            score = round(len(a & b) / len(union), 3)
            all_scores.append(score)
            if score >= threshold:
                flagged.append({
                    "rowA": items[i]["label"],
                    "rowB": items[j]["label"],
                    "similarity": score,
                })

    flagged.sort(key=lambda x: -x["similarity"])
    avg = round(sum(all_scores) / len(all_scores), 3) if all_scores else 0.0
    max_score = round(max(all_scores), 3) if all_scores else 0.0

    return {
        "flaggedPairs": flagged,
        "flaggedCount": len(flagged),
        "avgSimilarity": avg,
        "maxSimilarity": max_score,
        "threshold": threshold,
    }


def run_evaluation_pipeline(analysis_id: int, model: str | None, rows: list[Any]) -> dict:
    from app.config import settings

    evaluation_payload = {
        "analysis_id": str(analysis_id),
        "model": model,
        "rows": [r.to_dict() for r in rows],
    }

    try:
        resp = requests.post(
            f"{settings.RAG_PIPELINE_URL}/run-evaluation",
            json=evaluation_payload,
            timeout=600,
        )
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.Timeout:
        raise TimeoutError("Evaluation request timed out")
    except Exception as e:
        logger.error("Evaluation pipeline call failed for analysis %s: %s", analysis_id, e)
        raise RuntimeError(f"Evaluation service error: {e}") from e
