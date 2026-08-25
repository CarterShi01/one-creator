from dataclasses import dataclass

from ..domain import ArchitectureGraph
from .ports import SystemModelSource


@dataclass(slots=True)
class ArchitectureApplication:
    source: SystemModelSource

    def _model(self) -> ArchitectureGraph:
        return ArchitectureGraph(self.source.graph())

    def map(self) -> dict:
        return {"axes": self._model().map()}

    def locate(self, query: str) -> dict:
        return self._model().locate(query)

    def impact(self, query: str) -> dict:
        return self._model().impact(query)


__all__ = ["ArchitectureApplication"]
