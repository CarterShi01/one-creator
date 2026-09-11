"""ProjectContext routing across genres and existing project stores."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import yaml
from storage.api import FileStore, StorageCatalog
from storage.activation import CONTEXT_FILES_SCOPE, require_activation
from storage.model import validate_scope_value

from oc_app.platform.context_storage import ContextTree
from .domain import ProjectDocumentPolicy, default_document_policy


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
COLLECTIONS = (*GENRES, "memory", "notes", "resources")


class ProjectContextStorage:
    def __init__(self, catalog: StorageCatalog, *,
                 policy: Callable[[str], ProjectDocumentPolicy] | None = None,
                 workspace: Callable[[str], dict | None] | None = None,
                 authorize: Callable[[str, bool], str] | None = None,
                 desks=None) -> None:
        self._catalog = catalog
        self._genres = {row["id"]: row for row in GENRE_REGISTRY}
        self._policy = policy or (lambda _slug: default_document_policy())
        self._workspace = workspace
        self._authorize = authorize
        self._desks = desks

    def _access(self, slug, write=False, *, require_files=True):
        validate_scope_value("project", slug)
        if require_files:
            require_activation(CONTEXT_FILES_SCOPE, self._catalog)
        if self._authorize is None:
            raise PermissionError("Project context requires a trusted application authorization callback")
        return validate_scope_value("principal", self._authorize(slug, write))

    def list(self, slug: str, path: str = "", *, limit: int = 200) -> dict:
        principal = self._access(slug)
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        path = path.strip("/")
        if not path:
            return {"ref": f"project://{slug}/context", "kind": "listing",
                    "entries": [self._collection_entry(slug, name)
                                for name in COLLECTIONS[:limit]]}
        collection, separator, tail = path.partition("/")
        if collection in GENRES and self._genre_policy(slug, collection).location == "project-git":
            return {
                "ref": f"project://{slug}/context/{path}", "kind": "external-listing",
                "entries": [], "target": self._resolve_authorized(slug, collection, tail if separator else ""),
            }
        tree, relative = self._route(slug, path, principal=principal)
        return tree.list(relative, limit=limit)

    def read(self, slug: str, path: str, *, byte_budget: int) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug))
        return tree.read(relative, byte_budget=byte_budget)

    def write(self, slug: str, path: str, body: str, *, expected_etag: str | None) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        return tree.write(relative, body, expected_etag=expected_etag)

    def append(self, slug: str, path: str, body: str, *, title: str | None,
               expected_etag: str | None) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        return tree.append(relative, body, title=title, expected_etag=expected_etag)

    def resolve(self, slug: str, genre: str, path: str = "") -> dict:
        # Routing metadata is authorized discovery, not a physical file read.
        # Keep it usable before file cutover and for native project-Git routes.
        self._access(slug, require_files=False)
        return self._resolve_authorized(slug, genre, path)

    def _resolve_authorized(self, slug: str, genre: str, path: str = "") -> dict:
        """Only callers that already passed _access may use this branch."""
        if genre not in GENRES:
            raise ValueError(f"unknown Project document genre: {genre}")
        policy = self._genre_policy(slug, genre)
        tail = str(path or "").strip("/")
        ref = f"project://{slug}/context/{genre}" + (f"/{tail}" if tail else "")
        if policy.location == "desk":
            desk_path = f"projects/{slug}/documents/{genre}" + (f"/{tail}" if tail else "")
            return {
                "ref": ref, "genre": genre, "enabled": True,
                "location": "desk", "access": "project-context-api",
                "storage_ref": f"desk://{desk_path}", "relative_path": desk_path,
            }
        workspace = self._workspace(slug) if self._workspace is not None else None
        relative = f"docs/{genre}" + (f"/{tail}" if tail else "")
        return {
            "ref": ref, "genre": genre, "enabled": True,
            "location": "project-git", "access": "agent-native-workspace",
            "relative_path": relative,
            "workspace_ref": (workspace or {}).get("workspace_ref"),
            "machine_ref": (workspace or {}).get("machine_ref"),
            "workspace": (workspace or {}).get("workspace"),
            "available": bool(workspace and workspace.get("verification") == "confirmed"),
        }

    def _route(self, slug: str, path: str, *, principal: str) -> tuple[ContextTree, str]:
        collection, separator, tail = path.strip("/").partition("/")
        if collection not in COLLECTIONS:
            raise ValueError(f"unknown ProjectContext collection: {collection}")
        if collection in GENRES:
            policy = self._genre_policy(slug, collection)
            if policy.location == "project-git":
                target = self._resolve_authorized(slug, collection, tail if separator else "")
                raise ValueError(
                    "Project document is routed to project Git; use native workspace path "
                    + str(target["relative_path"])
                )
            location = self._catalog.location("desk.files")
            root = (location.root / location.relative_path / "projects" / slug
                    / "documents" / self._genres[collection]["path"])
            from .desk_context import DeskContextFiles
            if self._desks is None:
                raise PermissionError("central Project requires an injected Desk policy factory")
            files = DeskContextFiles(self._desks.for_principal(principal),
                                     f"projects/{slug}/documents/{collection}")
        else:
            location = self._catalog.location(f"project.{collection}", project=slug)
            root = location.root / location.relative_path
            files = FileStore(root)
        tree = ContextTree(root, ref_prefix=f"project://{slug}/context/{collection}", files=files)
        return tree, tail if separator else ""

    def _genre_policy(self, slug: str, genre: str):
        policy = self._policy(slug)
        if not policy.enabled:
            raise PermissionError(f"Project documents are disabled: project://{slug}")
        selected = policy.genre(genre)
        if not selected.enabled:
            raise PermissionError(f"Project document genre is disabled: {genre}")
        return selected

    def trash(self, slug: str, path: str, *, expected_etag: str) -> dict:
        tree, relative = self._route(slug, path, principal=self._access(slug, True))
        from .desk_context import DeskContextFiles
        if not isinstance(tree._files, DeskContextFiles):
            raise ValueError("only central Project documents support Desk trash")
        return tree._files.trash(tree._document(relative), expected_etag="sha256:" + expected_etag)

    def restore(self, slug: str, collection: str, trash_id: str) -> dict:
        tree, _ = self._route(slug, collection, principal=self._access(slug, True))
        from .desk_context import DeskContextFiles
        if not isinstance(tree._files, DeskContextFiles):
            raise ValueError("only central Project documents support Desk restore")
        return tree._files.restore(trash_id)

    def _collection_entry(self, slug: str, name: str) -> dict:
        entry = {"ref": f"project://{slug}/context/{name}",
                 "name": name, "kind": "collection",
                 "genre": self._genres.get(name)}
        if name in GENRES:
            policy = self._policy(slug)
            selected = policy.genre(name)
            entry.update(enabled=policy.enabled and selected.enabled,
                         location=selected.location)
        return entry


__all__ = ["COLLECTIONS", "GENRES", "GENRE_REGISTRY", "ProjectContextStorage", "load_genres"]
