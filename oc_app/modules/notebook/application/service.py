from dataclasses import dataclass

from .commands import capture
from .ports import NotebookRepository
from .queries import list_metadata, read, search


@dataclass(slots=True)
class NotebookApplication:
    repository: NotebookRepository

    def list_metadata(self, limit: int = 300) -> dict: return list_metadata(self.repository, limit)
    def search(self, query: str, limit: int = 40) -> dict: return search(self.repository, query, limit)
    def read(self, ref: str, byte_budget: int = 20_000) -> dict: return read(self.repository, ref, byte_budget)
    def capture(self, **request: object) -> dict: return capture(self.repository, **request)


__all__ = ["NotebookApplication"]
