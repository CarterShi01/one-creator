from dataclasses import dataclass

from contexture import current_graph

from ..domain import ArchitectureGraph


@dataclass(slots=True)
class ArchitectureApplication:
    def _model(self) -> ArchitectureGraph:
        return ArchitectureGraph(current_graph())

    def search(self, query: str, *, kind: str | None = None,
               under: str | None = None, limit: int = 12) -> dict:
        return self._model().search(query, kind=kind, under=under, limit=limit)

    def inspect(self, ref: str) -> dict:
        return self._model().inspect(ref)


__all__ = ["ArchitectureApplication"]
