from dataclasses import dataclass

from .commands import capture, create, delete, edit, move
from .ports import NotebookRepository
from .queries import list_metadata, read, search


@dataclass(slots=True)
class NotebookApplication:
    repository: NotebookRepository

    def list_metadata(self, limit: int = 300) -> dict: return list_metadata(self.repository, limit)
    def search(self, query: str, limit: int = 40) -> dict: return search(self.repository, query, limit)
    def read(self, ref: str, byte_budget: int = 20_000) -> dict: return read(self.repository, ref, byte_budget)
    def capture(self, **request: object) -> dict: return capture(self.repository, **request)
    def create(self, path: str, body: str) -> dict: return create(self.repository, path, body)
    def edit(self, ref: str, old_text: str, new_text: str, expected_mtime_ns: int | None = None) -> dict:
        return edit(self.repository, ref, old_text, new_text, expected_mtime_ns)
    def move(self, ref: str, destination: str, expected_mtime_ns: int | None = None) -> dict:
        return move(self.repository, ref, destination, expected_mtime_ns)
    def delete(self, ref: str, confirm_ref: str, expected_mtime_ns: int | None = None) -> dict:
        return delete(self.repository, ref, confirm_ref, expected_mtime_ns)


__all__ = ["NotebookApplication"]
