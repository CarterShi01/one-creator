"""Search and inspect the live compiled Contexture object graph."""

from __future__ import annotations

from typing import Any, Iterator, Protocol


class ContextNode(Protocol):
    kind: str
    name: str
    description: str


class CompiledGraph(Protocol):
    @property
    def roots(self) -> tuple[ContextNode, ...]: ...
    def walk(self) -> Iterator[tuple[str, ContextNode]]: ...
    def find(self, ref: str) -> ContextNode: ...
    def ref_of(self, node: ContextNode) -> str: ...
    def parent_of(self, node: ContextNode) -> ContextNode | None: ...
    def children_of(self, node: ContextNode) -> tuple[ContextNode, ...]: ...
    def uses_of(self, ref: str) -> tuple[str, ...]: ...
    def dependents_of(self, ref: str) -> tuple[str, ...]: ...


class ArchitectureGraph:
    """A global query view; normal Disclosure remains the navigation mechanism."""

    def __init__(self, graph: CompiledGraph) -> None:
        self._graph = graph

    def search(
        self, query: str, *, kind: str | None = None,
        under: str | None = None, limit: int = 12,
    ) -> dict[str, Any]:
        text = str(query or "").strip().lower()
        if not text:
            raise ValueError("query is required")
        if kind is not None and kind not in {"role", "skill", "tool"}:
            raise ValueError("kind must be role, skill, or tool")
        prefix = str(under or "").strip().strip("/")
        candidates = [
            (ref, node) for ref, node in self._graph.walk()
            if (kind is None or node.kind == kind)
            and (not prefix or ref == prefix or ref.startswith(prefix + "/"))
        ]
        exact_ref = [(ref, node) for ref, node in candidates if ref.lower() == text]
        exact_name = [(ref, node) for ref, node in candidates if node.name.lower() == text]
        matches = exact_ref or exact_name or [
            (ref, node) for ref, node in candidates
            if text in ref.lower()
            or text in node.name.lower()
            or text in node.description.lower()
        ]
        bounded = max(1, min(int(limit), 50))
        return {
            "query": query,
            "count": len(matches),
            "results": [self._card(ref, node) for ref, node in matches[:bounded]],
        }

    def inspect(self, ref: str) -> dict[str, Any]:
        """Inspect one exact object; ambiguity must be resolved by ``search`` first."""

        exact = str(ref or "").strip().strip("/")
        if not exact:
            raise ValueError("ref is required")
        node = self._graph.find(exact)
        parent = self._graph.parent_of(node)
        result: dict[str, Any] = {
            **self._card(exact, node),
            "parent": (
                self._card(self._graph.ref_of(parent), parent)
                if parent is not None else None
            ),
            "members": [
                self._card(self._graph.ref_of(member), member)
                for member in self._graph.children_of(node)
            ],
            "uses": [self._card(target, self._graph.find(target))
                     for target in self._graph.uses_of(exact)],
            "dependents": [self._card(source, self._graph.find(source))
                           for source in self._graph.dependents_of(exact)],
        }
        if node.kind == "tool":
            result["read_only"] = bool(getattr(node, "read_only", False))
        return result

    @staticmethod
    def _card(ref: str, node: ContextNode) -> dict[str, str]:
        return {
            "ref": ref,
            "kind": node.kind,
            "name": node.name,
            "description": node.description,
        }


__all__ = ["ArchitectureGraph"]
