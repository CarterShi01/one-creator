"""Markdown implementation of the Memory document repository port."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from storage.api import StorageCatalog
from storage.model import validate_scope_value

from ..model import GLOBAL_NAMES, MemoryRef


class MarkdownMemoryRepository:
    def __init__(self, catalog: StorageCatalog):
        self.catalog = catalog

    def _path(self, ref: MemoryRef) -> Path:
        if ref.scope == "global":
            return self.catalog.location("memory.global").path / ref.name
        return self.catalog.location("project.memory", project=ref.name).path / "memory.md"

    @staticmethod
    def _metadata(ref: MemoryRef, path: Path) -> dict:
        try:
            info = path.stat()
            size, modified = info.st_size, info.st_mtime_ns
        except FileNotFoundError:
            size, modified = 0, None
        return {"ref": ref.uri, "scope": ref.scope,
                ("name" if ref.scope == "global" else "slug"): ref.name,
                "bytes": int(size), "mtime_ns": modified}

    def list_metadata(self, *, projects=None, include_global=False) -> list[dict]:
        rows = []
        if include_global:
            for name in sorted(GLOBAL_NAMES):
                ref = MemoryRef("global", name)
                rows.append(self._metadata(ref, self._path(ref)))
        if projects is None:
            root = self.catalog.collection_path("project.memory")
            candidates = [] if not root.is_dir() else [entry.name for entry in root.iterdir()
                                                       if entry.is_dir() and not entry.is_symlink()]
        else:
            candidates = list(projects)
        for raw in sorted(set(candidates)):
            slug = validate_scope_value("project", raw)
            ref = MemoryRef("project", slug)
            rows.append(self._metadata(ref, self._path(ref)))
        return rows

    def read(self, ref: MemoryRef, *, byte_budget: int) -> dict:
        if type(byte_budget) is not int or byte_budget < 0:
            raise ValueError("byte_budget must be a non-negative integer")
        path = self._path(ref)
        with path.open("rb") as stream:
            kept = stream.read(byte_budget)
            more = stream.read(1)
        return {**self._metadata(ref, path), "body": kept.decode("utf-8"),
                "truncated": bool(more), "returned_bytes": len(kept)}

    def append(self, ref: MemoryRef, body: str, *, title: str | None = None) -> dict:
        text = str(body or "").strip()
        if not text:
            raise ValueError("Memory body must not be empty")
        path = self._path(ref)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat(timespec="minutes").replace("+00:00", "Z")
        entry = ("\n## %s (%s)\n%s\n" % (title, stamp, text) if title
                 else "\n- (%s) %s\n" % (stamp, text))
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(descriptor, entry.encode("utf-8"))
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        return {**self._metadata(ref, path), "appended_bytes": len(entry.encode("utf-8"))}
