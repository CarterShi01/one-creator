"""Small, storage-facing mechanics shared by Context Roles.

Text/ref/append semantics stay here; all file mechanics delegate to Storage.
P4 retires domain legacy routes, not this text facade. No second lock/temp writer.
"""

from __future__ import annotations

import hashlib
import base64
import binascii
import mimetypes
from pathlib import Path
from typing import Protocol, ContextManager
from storage import FileConflict, FileStore, UnsafePath, normalize_relative_path


_TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".json"}


class ContextConflict(RuntimeError):
    """A write lost its compare-and-swap; the HTTP adapter answers 409."""


def etag(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ContextFiles(Protocol):
    """An injected file capability need not expose a local filesystem root."""

    def locked(self, *, create: bool = False, shared: bool = False) -> ContextManager: ...
    def list(self, path: str = "", *, hash_content: bool = False, limit: int = 200) -> list[dict]: ...
    def read(self, path: str, *, byte_budget: int) -> dict: ...
    def write(self, path: str, data: bytes, *, expected_etag: str | None = None,
              create_only: bool = False, max_bytes: int | None = None) -> dict: ...
    def mkdir(self, path: str) -> dict: ...
    def move(self, source: str, target: str, *, expected_etag: str) -> dict: ...
    def trash(self, path: str, *, expected_etag: str) -> dict: ...
    def restore(self, trash_id: str) -> dict: ...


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
                     "kind": "directory" if row["kind"] == "directory" else "file"}
            if row["kind"] == "file":
                entry.update(bytes=row["size"], etag=row["etag"].removeprefix("sha256:"),
                             updated_at=row["mtime_ns"])
            elif isinstance(row.get("etag"), str):
                entry.update(bytes=row.get("size", 0),
                             etag=row["etag"].removeprefix("sha256:"))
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

    def read_blob(self, path: str, *, byte_budget: int = 262_144) -> dict:
        relative = self._entry(path)
        row = self._files.read(relative, byte_budget=byte_budget)
        data = row["data"]
        try:
            content = data.decode("utf-8")
            if "\x00" in content:
                raise UnicodeError("NUL-bearing content is binary")
            encoding = "utf-8"
        except UnicodeError:
            content = base64.b64encode(data).decode("ascii")
            encoding = "base64"
        return {
            "ref": self._ref(relative), "kind": "file", "content": content,
            "encoding": encoding, "mime_type": mimetypes.guess_type(relative)[0]
            or "application/octet-stream", "bytes": row["size"],
            "etag": row["etag"].removeprefix("sha256:"),
            "truncated": row["truncated"],
        }

    def write(self, path: str, body: str, *, expected_etag: str | None = None,
              create_only: bool = False) -> dict:
        """Write one text document; ``create_only`` refuses to replace an existing one."""
        if not isinstance(body, str):
            raise ValueError("body must be a string")
        data = body.encode("utf-8")
        if len(data) > 1_048_576:
            raise ValueError("body exceeds 1048576 bytes")
        try:
            self._files.write(self._document(path), data,
                              expected_etag=None if expected_etag is None else "sha256:" + expected_etag,
                              create_only=create_only and expected_etag is None,
                              max_bytes=1_048_576)
        except (FileConflict, FileExistsError) as error:
            if create_only and expected_etag is None:
                raise ContextConflict(
                    "a document already exists at this ref; read it and pass its etag "
                    "as expected_etag to replace it"
                ) from error
            raise ContextConflict("context etag mismatch") from error
        return {"ref": self._ref(path), "bytes": len(data), "etag": etag(data)}

    def write_blob(self, path: str, content: str, *, encoding: str,
                   expected_etag: str | None = None) -> dict:
        relative = self._entry(path)
        if encoding == "utf-8":
            data = content.encode("utf-8")
        elif encoding == "base64":
            try:
                data = base64.b64decode(content, validate=True)
            except (binascii.Error, ValueError) as error:
                raise ValueError("content is not valid base64") from error
        else:
            raise ValueError("encoding must be utf-8 or base64")
        if len(data) > 8 * 1024 * 1024:
            raise ValueError("Project Resource file exceeds 8388608 bytes")
        try:
            self._files.write(
                relative, data,
                expected_etag=None if expected_etag is None else "sha256:" + expected_etag,
                create_only=expected_etag is None, max_bytes=8 * 1024 * 1024,
            )
        except (FileConflict, FileExistsError) as error:
            raise ContextConflict("context etag mismatch") from error
        return {"ref": self._ref(relative), "bytes": len(data), "etag": etag(data)}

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

    def mkdir(self, path: str) -> dict:
        relative = self._entry(path)
        operation = getattr(self._files, "mkdir", None)
        if operation is None:
            raise ValueError("this Project Resource collection does not support directories")
        row = operation(relative)
        return {"ref": self._ref(relative), "name": relative.rsplit("/", 1)[-1],
                "kind": "directory", **self._revision(row)}

    def move(self, source: str, target: str, *, expected_etag: str) -> dict:
        source, target = self._entry(source), self._entry(target)
        operation = getattr(self._files, "move", None)
        if operation is None:
            raise ValueError("this Project Resource collection does not support move")
        row = operation(source, target, expected_etag="sha256:" + expected_etag)
        return {"ref": self._ref(target), "name": target.rsplit("/", 1)[-1],
                "kind": str(row.get("kind") or "file"), **self._revision(row)}

    def trash(self, path: str, *, expected_etag: str) -> dict:
        relative = self._entry(path)
        operation = getattr(self._files, "trash", None)
        if operation is None:
            raise ValueError("this Project Resource collection does not support trash")
        row = operation(relative, expected_etag="sha256:" + expected_etag)
        return {**row, "ref": self._ref(relative)}

    def restore(self, trash_id: str) -> dict:
        operation = getattr(self._files, "restore", None)
        if operation is None:
            raise ValueError("this Project Resource collection does not support restore")
        row = operation(trash_id)
        relative = self._entry(str(row["path"]))
        return {"ref": self._ref(relative), "name": relative.rsplit("/", 1)[-1],
                "kind": str(row.get("kind") or "file"), **self._revision(row)}

    @staticmethod
    def _entry(path: str) -> str:
        try:
            return normalize_relative_path(path)
        except UnsafePath as error:
            raise ValueError("invalid context path") from error

    @staticmethod
    def _document(path: str) -> str:
        relative = ContextTree._entry(path)
        if Path(relative).suffix.lower() not in _TEXT_SUFFIXES:
            raise ValueError("Context document must use .md, .txt, .yaml, .yml, or .json")
        return relative

    @staticmethod
    def _revision(row: object) -> dict:
        if not isinstance(row, dict):
            return {}
        result = {}
        if isinstance(row.get("size"), int):
            result["bytes"] = row["size"]
        if isinstance(row.get("etag"), str):
            result["etag"] = row["etag"].removeprefix("sha256:")
        return result

    def _ref(self, path: str) -> str:
        value = str(path or "").strip("/")
        return self.ref_prefix + (f"/{value}" if value else "")

    @staticmethod
    def _check_etag(current: bytes | None, expected: str | None) -> None:
        if expected is None:
            return
        actual = etag(current) if current is not None else None
        if actual != expected:
            raise ContextConflict(f"context etag mismatch: expected={expected}, actual={actual}")

__all__ = ["ContextConflict", "ContextFiles", "ContextTree", "etag"]
