"""Canonical Project paths over the existing Content Store.

The legacy documents/<genre> spelling is a physical layout, never a second
public namespace. A collision stops access instead of selecting either copy.
"""

from __future__ import annotations

from typing import Any

from storage import FileConflict
from ..domain.resource_paths import CONTROL_NAMES, LEGACY_GENRES, resource_path


METADATA_PATH = ".oc-meta/resources.json"
RECOVERY_PATH = ".oc-meta/resource-mutation.json"
MIGRATION_PATH = ".oc-meta/layout-migration.json"
LAYOUT_PATH = ".oc-meta/project-layout.json"


class ProjectLayoutConflict(FileConflict):
    """The physical tree cannot represent one unambiguous canonical tree."""


def canonical_legacy_path(path: str) -> str:
    head, _, tail = path.partition("/")
    if head == "documents" and tail.partition("/")[0] in LEGACY_GENRES:
        return tail
    return path


def _unique(rows: list[dict]) -> None:
    names: dict[str, str] = {}
    for row in rows:
        name = row["name"]
        previous = names.setdefault(name.casefold(), name)
        if previous != name:
            raise ProjectLayoutConflict(f"case-insensitive Project path collision: {previous}, {name}")


class CanonicalProjectFolder:
    """A path adapter, not another filesystem or transaction implementation."""

    def __init__(self, files: Any) -> None:
        self.raw = files

    def _exists(self, path: str) -> dict | None:
        try:
            return self.raw.stat(path, hash_content=False)
        except FileNotFoundError:
            return None

    def legacy_roots(self) -> dict[str, dict]:
        """The old genre folders that still live under documents/.

        Only a real ``documents/<genre>`` directory is a second spelling of a
        canonical path.  Whatever else a person or their OS left in documents/
        (a .DS_Store, a note, a folder of drafts) is outside the public tree:
        it stays on disk untouched and must not stop the Project from opening.
        The layout migration still names it as a blocker; everyday access
        does not fail on it.
        """

        documents = self._exists("documents")
        if documents is None or documents["kind"] != "directory":
            return {}
        rows = self.raw.list("documents", hash_content=False, limit=10_000)
        if len(rows) >= 10_000:
            raise ProjectLayoutConflict("legacy Project layout exceeds the inspection limit")
        roots = {row["name"]: row for row in rows
                 if row["name"] in LEGACY_GENRES and row["kind"] == "directory"}
        for name in roots:
            if self._exists(name) is not None:
                raise ProjectLayoutConflict(f"two physical roots represent the same Project URI: {name}")
        return roots

    def physical(self, path: str, *, allow_root: bool = False) -> str:
        value = resource_path(path, allow_root=allow_root)
        roots = self.legacy_roots()
        head = value.partition("/")[0]
        return f"documents/{value}" if head in roots else value

    def _row(self, row: dict, path: str) -> dict:
        return {**row, "path": path, "name": path.rsplit("/", 1)[-1]}

    def stat(self, path: str = "", *, hash_content: bool = True) -> dict:
        value = resource_path(path, allow_root=True)
        return self._row(self.raw.stat(self.physical(value, allow_root=True),
                                       hash_content=hash_content), value)

    def list(self, path: str = "", *, hash_content: bool = False, limit: int = 200) -> list[dict]:
        value = resource_path(path, allow_root=True)
        roots = self.legacy_roots()
        physical = self.physical(value, allow_root=True)
        try:
            rows = self.raw.list(physical, hash_content=hash_content, limit=10_000)
        except FileNotFoundError:
            if value:
                raise
            return []
        if len(rows) >= 10_000:
            raise ProjectLayoutConflict("Project directory exceeds the 9999-entry inspection limit")
        _unique(rows)
        if not value:
            rows = [row for row in rows
                    if row["name"] not in CONTROL_NAMES
                    and row["name"] != "documents" and not row["name"].startswith(".")]
            rows.extend(roots.values())
            _unique(rows)
            rows.sort(key=lambda row: row["name"])
        return [self._row(row, f"{value}/{row['name']}" if value else row["name"])
                for row in rows[:limit]]

    def _check_spelling(self, path: str) -> None:
        parts = resource_path(path).split("/")
        for index, name in enumerate(parts):
            parent = "/".join(parts[:index])
            try:
                rows = self.list(parent, hash_content=False, limit=10_000)
            except FileNotFoundError:
                return
            if len(rows) >= 10_000:
                raise ProjectLayoutConflict("Project path validation exceeds 9999 entries")
            for row in rows:
                if row["name"].casefold() == name.casefold() and row["name"] != name:
                    raise ProjectLayoutConflict(f"Project path spelling conflicts with {row['name']}")

    def read(self, path: str, *, byte_budget: int) -> dict:
        return self.raw.read(self.physical(path), byte_budget=byte_budget)

    def write(self, path: str, data: bytes, **options: Any) -> dict:
        self._check_spelling(path)
        return self._row(self.raw.write(self.physical(path), data, **options), path)

    def mkdir(self, path: str) -> None:
        self._check_spelling(path)
        self.raw.mkdir(self.physical(path))

    def move(self, source: str, target: str) -> None:
        self._check_spelling(source)
        self._check_spelling(target)
        self.raw.move(self.physical(source), self.physical(target))

    def delete(self, path: str, *, recursive: bool = False) -> None:
        self.raw.delete(self.physical(path), recursive=recursive)


__all__ = [
    "CanonicalProjectFolder", "CONTROL_NAMES", "LAYOUT_PATH", "LEGACY_GENRES",
    "METADATA_PATH", "MIGRATION_PATH", "ProjectLayoutConflict", "RECOVERY_PATH",
    "canonical_legacy_path", "resource_path",
]
