"""Storage-catalog adapter for the authoritative Memory Markdown documents."""

from __future__ import annotations

import os
import fcntl
from datetime import datetime
from pathlib import Path

from storage.api import StorageCatalog
from storage.model import validate_scope_value

from ..domain import GLOBAL_NAMES, MemoryRef


class MarkdownMemoryRepository:
    def __init__(self, catalog: StorageCatalog) -> None:
        self._catalog = catalog

    def _path(self, ref: MemoryRef) -> Path:
        if ref.scope == "global":
            return self._catalog.location("memory.global").path / ref.name
        return self._catalog.location("project.memory", project=ref.name).path / "memory.md"

    @staticmethod
    def _metadata(ref: MemoryRef, path: Path) -> dict:
        try:
            info = path.stat()
            size, mtime = int(info.st_size), int(info.st_mtime_ns)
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
        with path.open("rb") as stream:
            kept, more = stream.read(byte_budget), stream.read(1)
        return {**self._metadata(ref, path), "body": kept.decode("utf-8"), "truncated": bool(more), "returned_bytes": len(kept)}

    def append(self, ref: MemoryRef, body: str, *, title: str | None = None) -> dict:
        text = str(body or "").strip()
        if not text:
            raise ValueError("Memory body must not be empty")
        path = self._path(ref)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # This is a compatibility adapter: the existing Cockpit Memory wire
        # contract includes the human-local minute stamp in both the stored
        # Markdown and its ``appended_bytes`` receipt.  Keep that representation
        # while moving the authority and atomic write into this repository.
        stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
        entry = f"\n## {title} ({stamp})\n{text}\n" if title else f"\n- ({stamp}) {text}\n"
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(descriptor, entry.encode("utf-8")); os.fsync(descriptor)
        finally:
            os.close(descriptor)
        return {**self._metadata(ref, path), "appended_bytes": len(entry.encode("utf-8"))}

    def append_under_heading(self, ref: MemoryRef, heading: str, entry: str) -> dict:
        """Append one exact entry once, preserving the existing Markdown bytes.

        ADR ingestion needs a read/deduplicate/write critical section.  A
        sidecar lock makes concurrent Cockpit requests deterministic without
        claiming a new document authority or reserializing Markdown.
        """
        path = self._path(ref)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock_path = path.with_name(path.name + ".lock")
        with lock_path.open("a+", encoding="utf-8") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                existing = path.read_text(encoding="utf-8") if path.exists() else ""
                if entry in existing:
                    return {**self._metadata(ref, path), "deduped": True, "appended_bytes": 0}
                prefix = "" if heading in existing else "\n" + heading + "\n"
                payload = prefix + entry + "\n"
                descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                try:
                    os.write(descriptor, payload.encode("utf-8")); os.fsync(descriptor)
                finally:
                    os.close(descriptor)
                return {**self._metadata(ref, path), "deduped": False, "appended_bytes": len(payload.encode("utf-8"))}
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
