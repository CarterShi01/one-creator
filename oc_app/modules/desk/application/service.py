"""Application façade for a principal's durable Desk."""

from collections.abc import Callable
from dataclasses import dataclass
from storage.health import read_receipt

from ..api import DeskActor
from .ports import DeskRepositoryFactory


@dataclass(slots=True)
class DeskApplication:
    desks: DeskRepositoryFactory
    actor: Callable[[], DeskActor]

    def _desk(self):
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("the private OC Desk is currently founder-only")
        return self.desks.for_principal(actor.principal_id)

    def list_desk(self, path: str = "", limit: int = 200) -> dict:
        return self._desk().list_metadata(path, limit=limit)

    def search_desk(self, query: str, path: str = "", limit: int = 20) -> dict:
        desk = self._desk()  # resolve the real actor and founder gate first
        if not isinstance(query, str) or not query.strip() or len(query) > 2000 or any(ord(c) < 32 for c in query):
            raise ValueError("query must contain 1..2000 characters without control characters")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        return desk.search(query.strip(), path, limit=limit)

    def stat_desk(self, path: str = "") -> dict:
        return self._desk().stat(path)

    def read_desk(self, path: str, byte_budget: int = 262_144) -> dict:
        return self._desk().read(path, byte_budget=byte_budget)

    def write_desk(self, path: str, data: bytes, expected_etag: str | None = None) -> dict:
        return self._desk().write(path, data, expected_etag=expected_etag)

    def mkdir_desk(self, path: str) -> dict:
        return self._desk().mkdir(path)

    def move_desk(self, source: str, target: str, expected_etag: str) -> dict:
        return self._desk().move(source, target, expected_etag=expected_etag)

    def trash_desk(self, path: str, expected_etag: str) -> dict:
        return self._desk().trash(path, expected_etag=expected_etag)

    def restore_desk(self, trash_id: str) -> dict:
        return self._desk().restore(trash_id)

    def storage_health(self) -> dict:
        """Read the last safe receipt; never run Storage Doctor on a request."""
        return read_receipt()

__all__ = ["DeskApplication"]