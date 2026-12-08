"""
Thin client for querying Arize Phoenix via its GraphQL API.
Used by the /api/analyses/<id>/spans endpoint to feed the Monitor tab.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

import requests
from app.config import settings

_PROJECT_QUERY = """
{ projects { edges { node { id name } } } }
"""

_SPANS_QUERY = """
query Spans($projectId: ID!, $filter: String) {
  node(id: $projectId) {
    ... on Project {
      spans(first: 200, filterCondition: $filter, sort: { col: startTime, dir: asc }) {
        edges {
          node {
            spanId
            parentId
            name
            spanKind
            startTime
            latencyMs
            statusCode
            statusMessage
            attributes
          }
        }
      }
    }
  }
}
"""

_TIMEOUT = 10  # seconds


def _phoenix_url() -> str:
    return settings.PHOENIX_URL


def _post(query: str, variables: dict | None = None) -> dict:
    url = f"{_phoenix_url()}/graphql"
    payload = {"query": query, "variables": variables or {}}
    resp = requests.post(url, json=payload, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def get_project_id(project_name: str = "rag-pipeline") -> str | None:
    """Return the GraphQL node ID for the given Phoenix project name."""
    data = _post(_PROJECT_QUERY)
    for edge in data.get("data", {}).get("projects", {}).get("edges", []):
        node = edge.get("node", {})
        if node.get("name") == project_name:
            return node["id"]
    return None


def _parse_attributes(raw: str) -> dict:
    """Extract useful fields from a span's JSON attributes string."""
    try:
        attrs = json.loads(raw)
    except Exception:
        return {}

    result = {}

    model = attrs.get("llm", {}).get("model_name") or attrs.get("embedding", {}).get("provider")
    if model:
        result["model"] = model

    tokens = attrs.get("llm", {}).get("token_count", {})
    if tokens:
        result["tokensIn"] = tokens.get("prompt")
        result["tokensOut"] = tokens.get("completion")
        result["tokensTotal"] = tokens.get("total")

    inp = attrs.get("input", {}).get("value", "")
    out = attrs.get("output", {}).get("value", "")
    if inp:
        result["inputSnippet"] = inp[:300] + ("…" if len(inp) > 300 else "")
    if out:
        result["outputSnippet"] = out[:300] + ("…" if len(out) > 300 else "")

    return result


def get_spans_for_analysis(
    project_id: str,
    started_at: datetime | None = None,
    ended_at: datetime | None = None,
) -> list[dict]:
    """
    Return spans for the rag-pipeline project within the analysis time window.
    started_at / ended_at are naive UTC datetime objects.
    """
    def _to_z(dt: datetime) -> str:
        return dt.strftime("%Y-%m-%dT%H:%M:%S") + "Z"

    filter_condition = None
    if started_at:
        start = started_at - timedelta(seconds=60)
        filter_condition = f"start_time >= '{_to_z(start)}'"
        if ended_at:
            end = ended_at + timedelta(seconds=30)
            filter_condition += f" and start_time <= '{_to_z(end)}'"

    data = _post(_SPANS_QUERY, {"projectId": project_id, "filter": filter_condition})

    node = (data.get("data") or {}).get("node") or {}
    edges = (node.get("spans") or {}).get("edges") or []

    spans = []
    for edge in edges:
        n = edge.get("node", {})
        parsed = _parse_attributes(n.get("attributes", "{}"))
        spans.append({
            "spanId": n.get("spanId"),
            "parentId": n.get("parentId"),
            "name": n.get("name"),
            "spanKind": n.get("spanKind"),
            "startTime": n.get("startTime"),
            "latencyMs": n.get("latencyMs"),
            "statusCode": n.get("statusCode"),
            "statusMessage": n.get("statusMessage"),
            **parsed,
        })

    return spans
