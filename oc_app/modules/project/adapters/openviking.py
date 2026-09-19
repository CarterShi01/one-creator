"""Project-owned notes/resources; text mechanics remain in ContextTree."""

from storage import OpenVikingStore, UnsafePath, normalize_relative_path
from storage.api import validate_scope_value
from oc_app.platform.context_storage import ContextTree


class _ProjectTree(ContextTree):
    # Store rejects all other hidden names and hides them in listings. Its
    # .oc-meta escape hatch is for owner internals, never public Context paths.
    @staticmethod
    def _document(path: str) -> str:
        relative = ContextTree._document(path)
        if ".oc-meta" in relative.split("/"):
            raise UnsafePath("hidden Project context paths are forbidden")
        return relative

    def list(self, path: str = "", *, limit: int = 200) -> dict:
        relative = normalize_relative_path(path, allow_root=True)
        if ".oc-meta" in relative.split("/"):
            raise UnsafePath("hidden Project context paths are forbidden")
        return super().list(relative, limit=limit)


class OpenVikingProjectContextStorage:
    """Cold, root-Store injection; authorization belongs to ProjectContextStorage."""

    def __init__(self, store: OpenVikingStore) -> None:
        if store.prefix:
            raise ValueError("Project context requires the shared root Store")
        self.store = store

    def project_context(self, principal: str, project: str, collection: str) -> ContextTree:
        validate_scope_value("principal", principal)
        slug = validate_scope_value("project", project)
        if collection not in ("notes", "resources"):
            raise ValueError("Project content only owns notes/resources")
        return _ProjectTree(
            None, ref_prefix=f"project://{slug}/context/{collection}",
            files=self.store.scope(f"content/projects/{slug}/{collection}"),
        )


__all__ = ["OpenVikingProjectContextStorage"]