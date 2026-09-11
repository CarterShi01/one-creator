"""Memory-owned Markdown tree for one Task's execution record."""

from __future__ import annotations

from storage.api import StorageCatalog

from oc_app.platform.context_storage import ContextTree
from ..domain import task_context_ref


class TaskContextStorage:
    """Persist Task bodies without taking ownership of Task lifecycle or DAG."""

    def __init__(self, catalog: StorageCatalog) -> None:
        self._catalog = catalog

    def _tree(self, project: str, task_id: str) -> ContextTree:
        location = self._catalog.location("memory.task-context", project=project)
        root = location.root / location.relative_path / task_id / "context"
        return ContextTree(root, ref_prefix=task_context_ref(project, task_id))

    def list(self, project: str, task_id: str, path: str = "", *, limit: int = 200) -> dict:
        return self._tree(project, task_id).list(path, limit=limit)

    def read(self, project: str, task_id: str, path: str, *, byte_budget: int) -> dict:
        return self._tree(project, task_id).read(path, byte_budget=byte_budget)

    def write(self, project: str, task_id: str, path: str, body: str,
              *, expected_etag: str | None) -> dict:
        return self._tree(project, task_id).write(path, body, expected_etag=expected_etag)

    def append(self, project: str, task_id: str, path: str, body: str, *, title: str | None,
               expected_etag: str | None) -> dict:
        return self._tree(project, task_id).append(
            path, body, title=title, expected_etag=expected_etag,
        )


__all__ = ["TaskContextStorage"]
