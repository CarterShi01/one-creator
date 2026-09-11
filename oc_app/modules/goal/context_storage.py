"""Storage adapter for long-lived Goal context."""

from __future__ import annotations

from storage.api import StorageCatalog

from oc_app.platform.context_storage import ContextTree


class GoalContextStorage:
    def __init__(self, catalog: StorageCatalog) -> None:
        self._catalog = catalog

    def _tree(self, slug: str) -> ContextTree:
        location = self._catalog.location("goal.context", goal=slug)
        root = location.root / location.relative_path
        return ContextTree(root, ref_prefix=f"goal://{slug}/context")

    def list(self, slug: str, path: str = "", *, limit: int = 200) -> dict:
        return self._tree(slug).list(path, limit=limit)

    def read(self, slug: str, path: str, *, byte_budget: int) -> dict:
        return self._tree(slug).read(path, byte_budget=byte_budget)

    def write(self, slug: str, path: str, body: str, *, expected_etag: str | None) -> dict:
        return self._tree(slug).write(path, body, expected_etag=expected_etag)

    def append(self, slug: str, path: str, body: str, *, title: str | None,
               expected_etag: str | None) -> dict:
        return self._tree(slug).append(path, body, title=title, expected_etag=expected_etag)


__all__ = ["GoalContextStorage"]
