"""Storage adapter for Task-private execution context."""

from __future__ import annotations

from storage.api import StorageCatalog

from oc_app.platform.context_storage import ContextTree


class TaskContextStorage:
    def __init__(self, catalog: StorageCatalog) -> None:
        self._catalog = catalog

    def _tree(self, project: str, task_id: str) -> ContextTree:
        root = self._catalog.location("task.context", project=project).path / task_id / "context"
        return ContextTree(
            root,
            ref_prefix=f"kanban://{project}/_work/{task_id}/context",
        )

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
            path, body, title=title, expected_etag=expected_etag
        )


__all__ = ["TaskContextStorage"]
