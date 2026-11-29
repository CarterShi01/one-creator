"""One Project-owned content tree over the selected content provider."""

from collections.abc import Callable
from functools import partial
from typing import Any
from urllib.parse import quote

from storage.api import validate_scope_value
from .project_files import (
    ProjectContextFiles, ProjectFilesFactory, ProjectResourceAuditError,
)
from .resource_layout import resource_path
from oc_app.platform.context_storage import ContextTree


class _ProjectTree(ContextTree):
    def __init__(self, root: None, *, ref_prefix: str, files: ProjectContextFiles) -> None:
        super().__init__(root, ref_prefix=ref_prefix, files=files)
        self.resource_files = files

    @staticmethod
    def _document(path: str) -> str:
        return resource_path(path)

    @staticmethod
    def _entry(path: str) -> str:
        return resource_path(path)

    @property
    def project_files(self):
        return self.resource_files._project_files

    def _path(self, path: str) -> str:
        return self.resource_files._path(path)

    def _ref(self, path: str) -> str:
        value = str(path or "").strip("/")
        return self.ref_prefix + (f"/{quote(value, safe='/')}" if value else "")

    def list(self, path: str = "", *, limit: int = 200) -> dict:
        relative = resource_path(path, allow_root=True)
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        rows = self._files.list(relative, limit=limit + 1)
        entries = [{
            "ref": self._ref(row["path"]), "name": row["name"], "kind": row["kind"],
            "bytes": row.get("size", 0), "etag": row["etag"].removeprefix("sha256:"),
            "updated_at": row.get("mtime_ns"), "editable": True,
            "metadata": row.get("metadata"), "space_path": row.get("space_path"),
        } for row in rows[:limit]]
        return {"ref": self._ref(relative), "kind": "listing", "entries": entries,
                "count": len(entries), "truncated": len(rows) > limit, "writable": True}

    def read(self, path: str, *, byte_budget: int = 262_144) -> dict:
        return self.project_files.read_version(
            self._path(path), expected_etag=None, byte_budget=byte_budget)

    read_blob = read

    def read_bytes(self, path: str, *, byte_budget: int) -> dict:
        return self.project_files.read_bytes(self._path(path), byte_budget=byte_budget)

    def export_tree(self, *, max_file_bytes: int, max_entries: int, max_total_bytes: int) -> dict:
        return self.project_files.export_tree(
            max_file_bytes=max_file_bytes, max_entries=max_entries, max_total_bytes=max_total_bytes)

    def import_metadata(self, *, resources: dict, source: dict,
                        expected_revisions: dict[str, int] | None = None) -> dict:
        return self.project_files.import_metadata(
            resources=resources, source=source, expected_revisions=expected_revisions)

    def restore_history(self, entry_id: str) -> dict:
        return self.project_files.restore_history(entry_id)

    def _require_text(self, path: str) -> None:
        try:
            current = self.project_files.read_version(
                self._path(path), expected_etag=None, byte_budget=0)
        except FileNotFoundError:
            return
        if current["encoding"] != "utf-8":
            raise ValueError("binary Project Resources must be replaced with upload, not text editing")

    def _with_metadata_revision(self, path: str, mutate: Callable[[], dict]) -> dict:
        full = self._path(path)
        with self.resource_files.locked(create=True):
            before = self.project_files.metadata_revision(full)
            result = mutate()
            try:
                after = self.project_files.metadata_revision(full)
            except (OSError, ValueError, RuntimeError) as error:
                raise ProjectResourceAuditError(
                    "Project Resource committed but its attributable metadata revision is unavailable",
                    resource_ref=self._ref(path)) from error
            return {**result, "metadata_before_revision": before, "metadata_revision": after,
                    "metadata_changed": before != after}

    def write(self, path: str, body: str, *, expected_etag: str | None = None,
              create_only: bool = False) -> dict:
        if not isinstance(body, str) or "\x00" in body:
            raise ValueError("body must be NUL-free UTF-8 text; use upload for binary content")
        parent_write = super().write

        def mutate() -> dict:
            self._require_text(path)
            return parent_write(path, body, expected_etag=expected_etag, create_only=create_only)

        return self._with_metadata_revision(path, mutate)

    def write_blob(self, path: str, content: str, *, encoding: str,
                   expected_etag: str | None = None) -> dict:
        return self._with_metadata_revision(path, partial(
            super().write_blob, path, content, encoding=encoding, expected_etag=expected_etag))

    def mkdir(self, path: str) -> dict:
        return self._with_metadata_revision(path, partial(super().mkdir, path))

    def append(self, path: str, body: str, *, title: str | None = None,
               expected_etag: str | None = None) -> dict:
        if not isinstance(body, str) or "\x00" in body:
            raise ValueError("body must be NUL-free UTF-8 text")
        parent_append = super().append

        def mutate() -> dict:
            self._require_text(path)
            return parent_append(path, body, title=title, expected_etag=expected_etag)

        return self._with_metadata_revision(path, mutate)

    def read_version(self, path: str, *, expected_etag: str | None, byte_budget: int) -> dict:
        return self.project_files.read_version(
            self._path(path), expected_etag=expected_etag, byte_budget=byte_budget)

    def metadata(self, path: str) -> dict:
        return self.project_files.metadata(self._path(path))

    def update_metadata(self, path: str, *, expected_revision: int, changes: dict) -> dict:
        return self.project_files.update_metadata(
            self._path(path), expected_revision=expected_revision, changes=changes)

    def record_curation(self, path: str, *, receipt_ref: str, etag: str,
                        expected_revision: int, provenance: dict | None = None,
                        doc_type: str | None = None) -> dict:
        return self.project_files.record_curation(
            self._path(path), receipt_ref=receipt_ref, etag=etag, expected_revision=expected_revision,
            provenance=provenance, doc_type=doc_type)

    def candidates(self, *, query: str, limit: int) -> dict:
        return self.project_files.candidates(query=query, limit=limit)

    def recovery_status(self) -> dict:
        return self.project_files.recovery_status()

    def repair_metadata(self, recovery_id: str) -> dict:
        return self.project_files.repair_metadata(recovery_id)

    def preview_layout_migration(self) -> dict:
        from .resource_migration import ProjectLayoutMigration
        return ProjectLayoutMigration(self.project_files).preview()

    def apply_layout_migration(self, plan: dict) -> dict:
        from .resource_migration import ProjectLayoutMigration
        return ProjectLayoutMigration(self.project_files).apply(plan)


class ContentProjectContextStorage:
    """Cold, root-Store injection; authorization belongs to ProjectContextStorage."""

    def __init__(self, store: Any, *, history: Any = None) -> None:
        if store.prefix:
            raise ValueError("Project context requires the shared root Store")
        self.store = store
        self._files = ProjectFilesFactory(store, history=history)

    def project_context(self, principal: str, project: str, collection: str) -> ContextTree:
        validate_scope_value("principal", principal)
        slug = validate_scope_value("project", project)
        prefix = resource_path(collection, allow_root=True)
        project_files = self._files.for_project(principal, slug)
        return _ProjectTree(
            None, ref_prefix=f"project://{slug}/context" + (f"/{prefix}" if prefix else ""),
            files=ProjectContextFiles(project_files, prefix),
        )


__all__ = ["ContentProjectContextStorage"]
