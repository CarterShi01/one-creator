"""Task Context files below the space's ``work/`` directory (ADR 0156)."""

from __future__ import annotations

from typing import Any

from storage import UnsafePath, normalize_relative_path

from oc_app.kernel.references import task_context_ref
from oc_app.platform.context_storage import ContextTree


class _VisibleFiles:
    def __init__(self, files):
        self._files = files

    @staticmethod
    def _path(path, *, allow_root=False):
        relative = normalize_relative_path(path, allow_root=allow_root)
        if any(part.startswith(".") for part in relative.split("/")):
            raise UnsafePath("hidden Task Context paths are forbidden")
        return relative

    def locked(self, *, create=False, shared=False):
        return self._files.locked(create=create, shared=shared)

    def list(self, path="", *, hash_content=False, limit=200):
        return self._files.list(
            self._path(path, allow_root=True), hash_content=hash_content, limit=limit,
        )

    def read(self, path, *, byte_budget):
        return self._files.read(self._path(path), byte_budget=byte_budget)

    def write(self, path, data, *, expected_etag=None, create_only=False, max_bytes=None):
        return self._files.write(
            self._path(path), data, expected_etag=expected_etag,
            create_only=create_only, max_bytes=max_bytes,
        )


class ContentTaskContextStorage:
    """One Task's collaboration files at ``content/work/{task}/context``."""

    def __init__(self, store: Any):
        if store.prefix:
            raise ValueError("Task Context requires the shared root Store")
        self.store = store

    def _tree(self, task_id: str) -> ContextTree:
        task = str(task_id)
        if not task.isdigit() or not int(task):
            raise ValueError("Task Context requires a positive numeric task id")
        files = self.store.scope(f"content/work/{int(task)}/context")
        return ContextTree(None, ref_prefix=task_context_ref(task), files=_VisibleFiles(files))

    def list(self, task_id: str, path: str = "", *, limit: int = 200) -> dict:
        return self._tree(task_id).list(path, limit=limit)

    def read(self, task_id: str, path: str, *, byte_budget: int) -> dict:
        return self._tree(task_id).read(path, byte_budget=byte_budget)

    def write(self, task_id: str, path: str, body: str,
              *, expected_etag: str | None) -> dict:
        return self._tree(task_id).write(path, body, expected_etag=expected_etag)

    def append(self, task_id: str, path: str, body: str, *,
               title: str | None, expected_etag: str | None) -> dict:
        return self._tree(task_id).append(
            path, body, title=title, expected_etag=expected_etag,
        )


__all__ = ["ContentTaskContextStorage"]
