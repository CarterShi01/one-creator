"""ProjectContext routing across genres and existing project stores."""

from __future__ import annotations

from pathlib import Path

import yaml
from storage.api import StorageCatalog

from oc_app.platform.context_storage import ContextTree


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
    def __init__(self, catalog: StorageCatalog) -> None:
        self._catalog = catalog
        self._genres = {row["id"]: row for row in GENRE_REGISTRY}

    def list(self, slug: str, path: str = "", *, limit: int = 200) -> dict:
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        path = path.strip("/")
        if not path:
            return {"ref": f"project://{slug}/context", "kind": "listing",
                    "entries": [{"ref": f"project://{slug}/context/{name}",
                                 "name": name, "kind": "collection",
                                 "genre": self._genres.get(name)}
                                for name in COLLECTIONS[:limit]]}
        tree, relative = self._route(slug, path)
        return tree.list(relative, limit=limit)

    def read(self, slug: str, path: str, *, byte_budget: int) -> dict:
        tree, relative = self._route(slug, path)
        return tree.read(relative, byte_budget=byte_budget)

    def write(self, slug: str, path: str, body: str, *, expected_etag: str | None) -> dict:
        tree, relative = self._route(slug, path)
        return tree.write(relative, body, expected_etag=expected_etag)

    def append(self, slug: str, path: str, body: str, *, title: str | None,
               expected_etag: str | None) -> dict:
        tree, relative = self._route(slug, path)
        return tree.append(relative, body, title=title, expected_etag=expected_etag)

    def _route(self, slug: str, path: str) -> tuple[ContextTree, str]:
        collection, separator, tail = path.strip("/").partition("/")
        if collection not in COLLECTIONS:
            raise ValueError(f"unknown ProjectContext collection: {collection}")
        if collection in GENRES:
            root = (self._catalog.location("project.docs", project=slug).path
                    / self._genres[collection]["path"])
        else:
            root = self._catalog.location(f"project.{collection}", project=slug).path
        tree = ContextTree(root, ref_prefix=f"project://{slug}/context/{collection}")
        return tree, tail if separator else ""


__all__ = ["COLLECTIONS", "GENRES", "GENRE_REGISTRY", "ProjectContextStorage", "load_genres"]
