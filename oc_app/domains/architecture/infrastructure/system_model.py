"""Read-only adapter for the generated Architecture declaration view."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


_REPO = Path(__file__).resolve().parents[4]
_DEFAULT = _REPO / "architecture" / ".gen" / "views" / "system-model.v1.json"


class SystemModelRepository:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or _DEFAULT

    def graph(self) -> dict[str, Any]:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except OSError as error:
            raise RuntimeError(f"Architecture system model is unavailable: {self.path}") from error
        if not isinstance(value, dict) or not isinstance(value.get("nodes"), list) or not isinstance(value.get("edges"), list):
            raise ValueError("Architecture system model has invalid shape")
        return value

    def map(self) -> list[dict[str, Any]]:
        graph, index = self.graph(), self._index()
        by_axis: dict[str, list[str]] = {}
        for edge in graph["edges"]:
            if edge.get("rel") in {"belongs_to", "serves", "canon_of"} and str(edge.get("to", "")).startswith("axis."):
                by_axis.setdefault(edge["to"], []).append(edge.get("from"))
        result = []
        axes = sorted((node for node in graph["nodes"] if node.get("kind") == "axis"),
                      key=lambda node: (node.get("meta") or {}).get("ordinal") or 99)
        for axis in axes:
            members: dict[str, list[str]] = {}
            for ref in by_axis.get(axis["id"], []):
                member = index.get(ref)
                if member:
                    members.setdefault(member["kind"], []).append(ref)
            result.append({"id": axis["id"], "ordinal": (axis.get("meta") or {}).get("ordinal"),
                           "name": axis.get("title"), "question": axis.get("summary", ""),
                           "canon": (axis.get("meta") or {}).get("canon"),
                           "members": {key: sorted(value) for key, value in sorted(members.items())}})
        return result

    def locate(self, query: str) -> dict[str, Any]:
        graph, index, hits = self.graph(), self._index(), self._match(query)
        if not hits:
            return {"query": query, "found": False, "hint": "No architecture node matches; use map or an id, alias, title, or source path."}
        result = []
        for node in hits[:8]:
            axis, canon, managers, related = None, [], [], []
            for edge in graph["edges"]:
                if edge.get("from") == node["id"] and edge.get("rel") in {"belongs_to", "serves"} and str(edge.get("to", "")).startswith("axis."):
                    axis = edge["to"]
                if edge.get("to") == node["id"] and edge.get("rel") == "canon_of": canon.append(edge["from"])
                if node.get("kind") == "axis" and (node.get("meta") or {}).get("canon"):
                    candidate = "canon." + node["meta"]["canon"]
                    if candidate in index: canon.append(candidate)
                if edge.get("to") == node["id"] and edge.get("rel") == "manages": managers.append(edge["from"])
                if edge.get("from") == node["id"] and edge.get("rel") in {"part_of", "contains"}: related.append(edge["to"])
            axis_node = index.get(axis) if axis else None
            result.append({"id": node["id"], "kind": node.get("kind"), "title": node.get("title"), "summary": node.get("summary", ""),
                           "axis": {"id": axis, "name": axis_node.get("title") if axis_node else None},
                           "canon": [{"id": ref, "file": (index.get(ref) or {}).get("source_ref")} for ref in dict.fromkeys(canon)],
                           "managed_by": managers, "source_ref": node.get("source_ref"), "related": sorted(set(related))})
        return {"query": query, "found": True, "count": len(hits), "results": result}

    def impact(self, query: str) -> dict[str, Any]:
        graph, index, hits = self.graph(), self._index(), self._match(query)
        if not hits: return {"query": query, "found": False}
        node, axis = hits[0], None
        for edge in graph["edges"]:
            if edge.get("from") == node["id"] and edge.get("rel") in {"belongs_to", "serves"} and str(edge.get("to", "")).startswith("axis."): axis = edge["to"]
        out: dict[str, Any] = {"query": query, "found": True, "subject": node["id"], "declaration_source": node.get("source_ref"),
                               "same_axis": [], "canon_to_update": [], "managed_by": [], "constrained_by": [], "described_by": [],
                               "depends_on_me": [], "i_depend_on": [], "axis": axis}
        for edge in graph["edges"]:
            if edge.get("to") == node["id"]:
                relation = edge.get("rel")
                if relation == "canon_of": out["canon_to_update"].append({"id": edge["from"], "file": (index.get(edge["from"]) or {}).get("source_ref")})
                elif relation == "manages": out["managed_by"].append(edge["from"])
                elif relation in {"constrains", "describes"}: out["constrained_by" if relation == "constrains" else "described_by"].append({"id": edge["from"], "file": (index.get(edge["from"]) or {}).get("source_ref")})
                else: out["depends_on_me"].append({"id": edge["from"], "rel": relation})
            if edge.get("from") == node["id"] and edge.get("to") != axis: out["i_depend_on"].append({"id": edge.get("to"), "rel": edge.get("rel")})
            if axis and edge.get("to") == axis and edge.get("from") != node["id"] and edge.get("rel") in {"belongs_to", "serves"}: out["same_axis"].append(edge["from"])
        out["same_axis"], out["managed_by"] = sorted(set(out["same_axis"])), sorted(set(out["managed_by"]))
        return out

    def _index(self) -> dict[str, dict[str, Any]]:
        return {node["id"]: node for node in self.graph()["nodes"] if node.get("id")}

    def _match(self, query: str) -> list[dict[str, Any]]:
        text = str(query or "").strip()
        if not text: return []
        nodes, lowered = self.graph()["nodes"], text.lower()
        for predicate in (lambda node: node.get("id") == text,
                          lambda node: lowered in {str(alias).lower() for alias in (node.get("meta") or {}).get("aliases") or []},
                          lambda node: str(node.get("title", "")).lower() == lowered,
                          lambda node: node.get("source_ref") and (text == node["source_ref"] or text.rstrip("/") == node["source_ref"].rstrip("/"))):
            matches = [node for node in nodes if predicate(node)]
            if matches: return matches
        return [node for node in nodes if lowered in str(node.get("id", "")).lower() or lowered in str(node.get("title", "")).lower()]
