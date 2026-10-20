"""OpenViking adapter for task files inside the unified Project Resource tree."""

from __future__ import annotations

from storage import OpenVikingStore, UnsafePath, normalize_relative_path
from storage.api import validate_scope_value

from oc_app.platform.context_storage import ContextTree


class _VisibleFiles:
    def __init__(self, files, excluded=()):
        self._files, self._excluded = files, excluded

    def _path(self, path, *, allow_root=False):
        relative = normalize_relative_path(path, allow_root=allow_root)
        if any(part.startswith(".") for part in relative.split("/")):
            raise UnsafePath("hidden Project Resource paths are forbidden")
        if relative.split("/")[0] in self._excluded:
            raise PermissionError("Task Resources must be accessed through their canonical ref")
        return relative

    def locked(self, *, create=False, shared=False):
        return self._files.locked(create=create, shared=shared)

    def list(self, path="", *, hash_content=False, limit=200):
        relative = self._path(path, allow_root=True)
        rows = self._files.list(
            relative, hash_content=hash_content,
            limit=min(10_000, limit + len(self._excluded)),
        )
        return [
            row for row in rows
            if row["path"].split("/")[0] not in self._excluded
        ][:limit]

    def read(self, path, *, byte_budget):
        return self._files.read(self._path(path), byte_budget=byte_budget)

    def write(self, path, data, *, expected_etag=None, create_only=False, max_bytes=None):
        return self._files.write(
            self._path(path), data, expected_etag=expected_etag,
            create_only=create_only, max_bytes=max_bytes,
        )


class OpenVikingTaskContextStorage:
    """Task collaboration files addressed as a branch of their Project."""

    def __init__(self, store: OpenVikingStore):
        if store.prefix:
            raise ValueError("Task Resources require the shared root Store")
        self.store = store

    def _tree(self, project: str, task_id: str) -> ContextTree:
        validate_scope_value("project", project)
        task = str(task_id)
        if not task.isdigit() or not int(task):
            raise ValueError("Task Resource requires a positive numeric task id")
        ref = f"project://{project}/work/tasks/{task}/context"
        files = self.store.scope(f"content/projects/{project}/work/tasks/{task}/context")
        return ContextTree(None, ref_prefix=ref, files=_VisibleFiles(files))

    def list(self, project: str, task_id: str, path: str = "", *, limit: int = 200) -> dict:
        return self._tree(project, task_id).list(path, limit=limit)

    def read(self, project: str, task_id: str, path: str, *, byte_budget: int) -> dict:
        return self._tree(project, task_id).read(path, byte_budget=byte_budget)

    def write(self, project: str, task_id: str, path: str, body: str,
              *, expected_etag: str | None) -> dict:
        return self._tree(project, task_id).write(path, body, expected_etag=expected_etag)

    def append(self, project: str, task_id: str, path: str, body: str, *,
               title: str | None, expected_etag: str | None) -> dict:
        return self._tree(project, task_id).append(
            path, body, title=title, expected_etag=expected_etag,
        )


__all__ = ["OpenVikingTaskContextStorage"]
