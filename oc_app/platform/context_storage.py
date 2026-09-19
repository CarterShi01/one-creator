"""Small, storage-facing mechanics shared by Context Roles.

Text/ref/append semantics stay here; all file mechanics delegate to Storage.
P4 retires domain legacy routes, not this text facade. No second lock/temp writer.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Protocol, ContextManager
from storage import FileConflict, FileStore, UnsafePath, normalize_relative_path


_TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".json"}


def etag(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ContextFiles(Protocol):
    """An injected file capability need not expose a local filesystem root."""

    def locked(self, *, create: bool = False, shared: bool = False) -> ContextManager: ...
    def list(self, path: str = "", *, hash_content: bool = False, limit: int = 200) -> list[dict]: ...
    def read(self, path: str, *, byte_budget: int) -> dict: ...
    def write(self, path: str, data: bytes, *, expected_etag: str | None = None,
              create_only: bool = False, max_bytes: int | None = None) -> dict: ...


class ContextTree:
    """Read and mutate text documents below one resolved Storage root."""

    def __init__(self, root: Path | None, *, ref_prefix: str, files: ContextFiles | None = None) -> None:
        if root is None and files is None:
            raise ValueError("remote Context requires an explicit file capability")
        self.root = root
        self.ref_prefix = ref_prefix.rstrip("/")
        self._files = files if files is not None else FileStore(root)
        if root is not None and getattr(self._files, "root", None) != root:
            raise ValueError("Context file capability root mismatch")

    def list(self, path: str = "", *, limit: int = 200) -> dict:
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        relative = normalize_relative_path(path, allow_root=True)
        try:
            rows = self._files.list(relative, hash_content=True, limit=limit)
        except FileNotFoundError:
            rows = []
        entries = []
        for row in rows[:limit]:
            entry = {"ref": self._ref(row["path"]), "name": row["name"],
                     "kind": "directory" if row["kind"] == "directory" else "document"}
            if row["kind"] == "file":
                entry.update(bytes=row["size"], etag=row["etag"].removeprefix("sha256:"),
                             updated_at=row["mtime_ns"])
            entries.append(entry)
        return {"ref": self._ref(path), "kind": "listing", "entries": entries}

    def read(self, path: str, *, byte_budget: int = 262_144) -> dict:
        if type(byte_budget) is not int or not 0 <= byte_budget <= 1_048_576:
            raise ValueError("byte_budget must be an integer between 0 and 1048576")
        row = self._files.read(self._document(path), byte_budget=byte_budget)
        return {"ref": self._ref(path), "kind": "document",
                "content": row["data"].decode("utf-8", errors="replace"),
                "bytes": row["size"], "etag": row["etag"].removeprefix("sha256:"),
                "truncated": row["truncated"]}

    def write(self, path: str, body: str, *, expected_etag: str | None = None) -> dict:
        if not isinstance(body, str):
            raise ValueError("body must be a string")
        data = body.encode("utf-8")
        if len(data) > 1_048_576:
            raise ValueError("body exceeds 1048576 bytes")
        try:
            self._files.write(self._document(path), data,
                              expected_etag=None if expected_etag is None else "sha256:" + expected_etag,
                              max_bytes=1_048_576)
        except FileConflict as error:
            raise RuntimeError("context etag mismatch") from error
        return {"ref": self._ref(path), "bytes": len(data), "etag": etag(data)}

    def append(self, path: str, body: str, *, title: str | None = None,
               expected_etag: str | None = None) -> dict:
        relative = self._document(path)
        addition = body.strip()
        if not addition:
            raise ValueError("body must not be empty")
        if title:
            addition = f"## {title.strip()}\n\n{addition}"
        with self._files.locked(create=True):
            try:
                row = self._files.read(relative, byte_budget=4_194_305)
            except FileNotFoundError:
                row = None
            current = row["data"] if row else b""
            if row and row["size"] > 4_194_304:
                raise ValueError("appended document exceeds 4194304 bytes")
            self._check_etag(current if row else None, expected_etag)
            prefix = b"" if not current else (b"\n" if current.endswith(b"\n") else b"\n\n")
            data = current + prefix + addition.encode("utf-8") + b"\n"
            if len(data) > 4_194_304:
                raise ValueError("appended document exceeds 4194304 bytes")
            self._files.write(relative, data, expected_etag=row["etag"] if row else None,
                              create_only=row is None, max_bytes=4_194_304)
        return {"ref": self._ref(path), "bytes": len(data), "etag": etag(data)}

    def trash(self, path: str, *, expected_etag: str) -> dict:
        operation = getattr(self._files, "trash", None)
        if operation is None:
            raise ValueError("only central Project documents support Desk trash")
        return operation(self._document(path), expected_etag="sha256:" + expected_etag)

    def restore(self, trash_id: str) -> dict:
        operation = getattr(self._files, "restore", None)
        if operation is None:
            raise ValueError("only central Project documents support Desk restore")
        return operation(trash_id)

    @staticmethod
    def _document(path: str) -> str:
        try:
            relative = normalize_relative_path(path)
        except UnsafePath as error:
            raise ValueError("invalid context path") from error
        if Path(relative).suffix.lower() not in _TEXT_SUFFIXES:
            raise ValueError("Context document must use .md, .txt, .yaml, .yml, or .json")
        return relative

    def _ref(self, path: str) -> str:
        value = str(path or "").strip("/")
        return self.ref_prefix + (f"/{value}" if value else "")

    @staticmethod
    def _check_etag(current: bytes | None, expected: str | None) -> None:
        if expected is None:
            return
        actual = etag(current) if current is not None else None
        if actual != expected:
            raise RuntimeError(f"context etag mismatch: expected={expected}, actual={actual}")

__all__ = ["ContextFiles", "ContextTree", "etag"]
