"""ProjectContext routing across genres and existing project stores."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from storage.model import validate_scope_value

from oc_app.platform.context_storage import ContextTree
from .domain.resource_paths import resource_path


_GENRE_IDS = ("product", "design", "adr", "research", "runbook", "reference")


def load_genres(path: Path | None = None) -> tuple[dict, ...]:
    source = path or Path(__file__).with_name("context_genres.yaml")
    document = yaml.safe_load(source.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError("invalid ProjectContext genre registry")
    rows = document.get("genres")
    if document.get("schema_version") != 1 or not isinstance(rows, list):
        raise ValueError("invalid ProjectContext genre registry")
    required = {"id", "path", "purpose", "mode"}
    if any(not isinstance(row, dict) or set(row) != required for row in rows):
        raise ValueError("ProjectContext genre entries require id/path/purpose/mode")
    ids = tuple(str(row["id"]) for row in rows)
    paths = tuple(str(row["path"]) for row in rows)
    if ids != _GENRE_IDS or len(paths) != len(set(paths)) or any(
            not path or "/" in path or path in {".", ".."} for path in paths):
        raise ValueError("ProjectContext genre registry is not the closed six-genre set")
    return tuple(dict(row) for row in rows)


GENRE_REGISTRY = load_genres()
GENRES = tuple(row["id"] for row in GENRE_REGISTRY)
# Compatibility hints for legacy readers, never a path or permission whitelist.
COLLECTIONS = (*GENRES, "notes", "resources")


class ProjectContextStorage:
    def __init__(self, *,
                 authorize: Callable[[str, bool], str] | None = None,
                 context_factory: Callable[[str, str, str], ContextTree | None] | None = None,
                 require_content_ready: Callable[[], None] | None = None) -> None:
        self._authorize = authorize
        if context_factory is not None and require_content_ready is None:
            raise ValueError("injected context factory requires a readiness gate")
        self._context_factory = context_factory
        self._require_content_ready = require_content_ready

    def _access(self, slug, write=False, *, require_files=True):
        validate_scope_value("project", slug)
        if self._authorize is None:
            raise PermissionError("Project context requires a trusted application authorization callback")
        principal = validate_scope_value("principal", self._authorize(slug, write))
        if require_files:
            if self._require_content_ready is not None:
                self._require_content_ready()
            else:
                raise RuntimeError("Project content storage is not ready")
        return principal

    def list(self, slug: str, path: str = "", *, limit: int = 200) -> dict:
        principal = self._access(slug)
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        tree, relative = self._route(slug, path, principal=principal)
        return tree.list(relative, limit=limit)

    def read(self, slug: str, path: str, *, byte_budget: int) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug))
        return tree.read(relative, byte_budget=byte_budget)

    def write(self, slug: str, path: str, body: str, *, expected_etag: str | None) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        # Without an etag a write only creates; replacing needs the etag read.
        return tree.write(relative, body, expected_etag=expected_etag,
                          create_only=expected_etag is None)

    def upload(self, slug: str, path: str, content: str, *, encoding: str,
               expected_etag: str | None) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        return tree.write_blob(
            relative, content, encoding=encoding, expected_etag=expected_etag,
        )

    def append(self, slug: str, path: str, body: str, *, title: str | None,
               expected_etag: str | None) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        return tree.append(relative, body, title=title, expected_etag=expected_etag)

    def mkdir(self, slug: str, path: str) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        return tree.mkdir(relative)

    def move(self, slug: str, source: str, target: str, *, expected_etag: str) -> dict:
        tree, relative_source = self._route(
            slug, source, principal=self._access(slug, True),
        )
        _, relative_target = self._route(
            slug, target, principal=self._access(slug, True),
        )
        return tree.move(relative_source, relative_target, expected_etag=expected_etag)

    def _route(self, slug: str, path: str, *, principal: str) -> tuple[Any, str]:
        relative = resource_path(path, allow_root=True)
        if self._context_factory is None:
            raise RuntimeError("Project content storage is not ready")
        tree = self._context_factory(principal, slug, "")
        if tree is None:
            raise RuntimeError("Project content route is unavailable")
        return tree, relative

    def read_version(self, slug: str, path: str, *, expected_etag: str | None,
                     byte_budget: int) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug))
        return tree.read_version(relative, expected_etag=expected_etag, byte_budget=byte_budget)

    def metadata(self, slug: str, path: str) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug))
        return tree.metadata(relative)

    def read_bytes(self, slug: str, path: str, *, byte_budget: int) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug))
        return tree.read_bytes(relative, byte_budget=byte_budget)

    def export_tree(self, slug: str, *, max_file_bytes: int, max_entries: int,
                    max_total_bytes: int = 1_073_741_824) -> dict:
        tree, _ = self._route(slug, "", principal=self._access(slug))
        return tree.export_tree(max_file_bytes=max_file_bytes, max_entries=max_entries,
                                max_total_bytes=max_total_bytes)

    def import_metadata(self, slug: str, *, resources: dict, source: dict,
                        expected_revisions: dict[str, int] | None = None) -> dict:
        tree, _ = self._route(slug, "", principal=self._access(slug, True))
        return tree.import_metadata(resources=resources, source=source, expected_revisions=expected_revisions)

    def restore_history(self, slug: str, entry_id: str) -> dict:
        self._access(slug)
        tree, _ = self._route(slug, "", principal=self._access(slug, True))
        return tree.restore_history(entry_id)

    def update_metadata(self, slug: str, path: str, *, expected_revision: int, changes: dict) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        return tree.update_metadata(relative, expected_revision=expected_revision, changes=changes)

    def record_curation(self, slug: str, path: str, *, receipt_ref: str, etag: str,
                        expected_revision: int, provenance: dict | None = None,
                        doc_type: str | None = None) -> dict:
        """Trusted promotion-owner hook; not an ordinary metadata-edit field."""
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        return tree.record_curation(relative, receipt_ref=receipt_ref, etag=etag,
                                    expected_revision=expected_revision,
                                    provenance=provenance, doc_type=doc_type)

    def candidates(self, slug: str, *, query: str = "", limit: int = 32) -> dict:
        tree, _ = self._route(slug, "", principal=self._access(slug))
        return tree.candidates(query=query, limit=limit)

    def recovery_status(self, slug: str) -> dict:
        tree, _ = self._route(slug, "", principal=self._access(slug))
        return tree.recovery_status()

    def repair_metadata(self, slug: str, recovery_id: str) -> dict:
        tree, _ = self._route(slug, "", principal=self._access(slug, True))
        return tree.repair_metadata(recovery_id)

    def preview_layout_migration(self, slug: str) -> dict:
        tree, _ = self._route(slug, "", principal=self._access(slug))
        return tree.preview_layout_migration()

    def apply_layout_migration(self, slug: str, plan: dict) -> dict:
        tree, _ = self._route(slug, "", principal=self._access(slug, True))
        return tree.apply_layout_migration(plan)

    def trash(self, slug: str, path: str, *, expected_etag: str) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        return tree.trash(relative, expected_etag=expected_etag)

__all__ = ["COLLECTIONS", "GENRES", "GENRE_REGISTRY", "ProjectContextStorage", "load_genres"]
