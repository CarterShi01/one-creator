"""Storage-catalog adapter for the authoritative Memory Markdown documents."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from storage.api import FileStore, StorageCatalog
from storage.model import validate_scope_value

from ..domain import GLOBAL_NAMES, MemoryRef


class MarkdownMemoryRepository:
    def __init__(self, catalog: StorageCatalog) -> None:
        self._catalog = catalog

    def _path(self, ref: MemoryRef) -> Path:
        if ref.scope == "global":
            location = self._catalog.location("memory.global")
            return location.root / location.relative_path / ref.name
        location = self._catalog.location("project.memory", project=ref.name)
        return location.root / location.relative_path / "memory.md"

    @staticmethod
    def _metadata(ref: MemoryRef, path: Path) -> dict:
        try:
            info = FileStore(path.parent).stat(path.name, hash_content=False)
            size, mtime = info["size"], info["mtime_ns"]
        except FileNotFoundError:
            size, mtime = 0, None
        return {"ref": ref.uri, "scope": ref.scope, "name" if ref.scope == "global" else "slug": ref.name,
                "bytes": size, "mtime_ns": mtime}

    def list_metadata(self, *, projects: list[str] | None = None, include_global: bool = False) -> list[dict]:
        rows: list[dict] = []
        if include_global:
            rows.extend(self._metadata(MemoryRef("global", name), self._path(MemoryRef("global", name))) for name in sorted(GLOBAL_NAMES))
        if projects is None:
            root = self._catalog.collection_path("project.memory")
            projects = [] if not root.is_dir() else [entry.name for entry in root.iterdir() if entry.is_dir() and not entry.is_symlink()]
        for slug in sorted(set(projects)):
            ref = MemoryRef("project", validate_scope_value("project", slug))
            rows.append(self._metadata(ref, self._path(ref)))
        return rows

    def read(self, ref: MemoryRef, *, byte_budget: int) -> dict:
        if type(byte_budget) is not int or byte_budget < 0:
            raise ValueError("byte_budget must be a non-negative integer")
        path = self._path(ref)
        with FileStore(path.parent).stream(path.name) as stream:
            kept, more = stream.read(byte_budget), stream.read(1)
        return {**self._metadata(ref, path), "body": kept.decode("utf-8"), "truncated": bool(more), "returned_bytes": len(kept)}

    def append(self, ref: MemoryRef, body: str, *, title: str | None = None) -> dict:
        text = str(body or "").strip()
        if not text:
            raise ValueError("Memory body must not be empty")
        path = self._path(ref)
        # This is a compatibility adapter: the existing Cockpit Memory wire
        # contract includes the human-local minute stamp in both the stored
        # Markdown and its ``appended_bytes`` receipt.  Keep that representation
        # while moving the authority and atomic write into this repository.
        stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
        entry = f"\n## {title} ({stamp})\n{text}\n" if title else f"\n- ({stamp}) {text}\n"
        files = FileStore(path.parent)
        with files.locked(create=True):
            self._append_bytes(files, path.name, entry.encode("utf-8"))
        return {**self._metadata(ref, path), "appended_bytes": len(entry.encode("utf-8"))}

    def append_under_heading(self, ref: MemoryRef, heading: str, entry: str) -> dict:
        """Append one exact entry once, preserving the existing Markdown bytes.

        ADR ingestion needs a read/deduplicate/write critical section.  A
        shared Storage root lock makes concurrent Cockpit requests deterministic without
        claiming a new document authority or reserializing Markdown.
        """
        path = self._path(ref)
        files = FileStore(path.parent)
        with files.locked(create=True):
            try:
                with files.stream(path.name) as stream:
                    existing = stream.read().decode("utf-8")
            except FileNotFoundError:
                existing = ""
            if entry in existing:
                return {**self._metadata(ref, path), "deduped": True, "appended_bytes": 0}
            prefix = "" if heading in existing else "\n" + heading + "\n"
            payload = prefix + entry + "\n"
            self._append_bytes(files, path.name, payload.encode("utf-8"))
            return {**self._metadata(ref, path), "deduped": False, "appended_bytes": len(payload.encode("utf-8"))}

    @staticmethod
    def _append_bytes(files: FileStore, name: str, addition: bytes):
        """Domain append under the shared lock, streaming the old body unchanged."""
        try:
            row = files.stat(name)
        except FileNotFoundError:
            files.write(name, addition, create_only=True)
            return

        def chunks():
            with files.stream(name) as stream:
                yield from iter(lambda: stream.read(1024 * 1024), b"")
            yield addition

        files.write(name, chunks(), expected_etag=row["etag"])
