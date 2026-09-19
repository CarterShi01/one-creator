"""Storage adapter for long-lived Goal context."""

from __future__ import annotations

from storage import OpenVikingStore, UnsafePath, normalize_relative_path
from storage.api import validate_scope_value

from oc_app.platform.context_storage import ContextTree


class GoalContextStorage:
    """Goal-owned remote text; GoalApplication retains authorization/lifecycle gates."""

    def __init__(self, store: OpenVikingStore | None = None) -> None:
        self.store = store if store is not None else OpenVikingStore()
        if self.store.prefix:
            raise ValueError("Goal context requires the shared root Store")

    def _tree(self, slug: str, path: str = "") -> ContextTree:
        validate_scope_value("goal", slug)
        relative = normalize_relative_path(path, allow_root=True)
        # Store handles all other unsafe/hidden paths. Never expose its owner
        # metadata escape hatch via the public Goal Context text API.
        if ".oc-meta" in relative.split("/"):
            raise UnsafePath("hidden Goal context paths are forbidden")
        self.store.require_ready()
        return ContextTree(None, ref_prefix=f"goal://{slug}/context",
                           files=self.store.scope(f"content/goals/{slug}/context"))

    def list(self, slug: str, path: str = "", *, limit: int = 200) -> dict:
        return self._tree(slug, path).list(path, limit=limit)

    def read(self, slug: str, path: str, *, byte_budget: int) -> dict:
        return self._tree(slug, path).read(path, byte_budget=byte_budget)

    def write(self, slug: str, path: str, body: str, *, expected_etag: str | None) -> dict:
        return self._tree(slug, path).write(path, body, expected_etag=expected_etag)

    def append(self, slug: str, path: str, body: str, *, title: str | None,
               expected_etag: str | None) -> dict:
        return self._tree(slug, path).append(path, body, title=title, expected_etag=expected_etag)


__all__ = ["GoalContextStorage"]
