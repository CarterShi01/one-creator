"""Small, storage-facing mechanics shared by Context Roles.

This module is deliberately not a Context domain model.  It only provides the
safe filesystem operations used by domain-facing storage facades.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from contextlib import contextmanager
import fcntl
from pathlib import Path


_TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".json"}


def etag(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ContextTree:
    """Read and mutate text documents below one resolved Storage root."""

    def __init__(self, root: Path, *, ref_prefix: str) -> None:
        self.root = root
        self.ref_prefix = ref_prefix.rstrip("/")

    def list(self, path: str = "", *, limit: int = 200) -> dict:
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        base = self._resolve(path, allow_missing=True)
        if not base.exists():
            return {"ref": self._ref(path), "kind": "listing", "entries": []}
        if not base.is_dir() or base.is_symlink():
            raise NotADirectoryError(self._ref(path))
        entries = []
        for candidate in sorted(base.iterdir(), key=lambda value: value.name):
            if candidate.is_symlink() or candidate.name.startswith(".oc-context-"):
                continue
            relative = candidate.relative_to(self.root).as_posix()
            row = {"ref": self._ref(relative), "name": candidate.name,
                   "kind": "directory" if candidate.is_dir() else "document"}
            if candidate.is_file():
                stat = candidate.stat()
                row.update({"bytes": stat.st_size, "etag": self._file_etag(candidate),
                            "updated_at": stat.st_mtime_ns})
            entries.append(row)
            if len(entries) >= limit:
                break
        return {"ref": self._ref(path), "kind": "listing", "entries": entries}

    def read(self, path: str, *, byte_budget: int = 262_144) -> dict:
        if type(byte_budget) is not int or not 0 <= byte_budget <= 1_048_576:
            raise ValueError("byte_budget must be an integer between 0 and 1048576")
        target = self._document(path, must_exist=True)
        if target.suffix.lower() not in _TEXT_SUFFIXES:
            raise ValueError("Context read supports text documents only")
        digest = hashlib.sha256()
        visible = bytearray()
        size = 0
        with target.open("rb") as stream:
            for chunk in iter(lambda: stream.read(131_072), b""):
                size += len(chunk)
                digest.update(chunk)
                if len(visible) < byte_budget:
                    visible.extend(chunk[:byte_budget - len(visible)])
        return {"ref": self._ref(path), "kind": "document",
                "content": bytes(visible).decode("utf-8", errors="replace"),
                "bytes": size, "etag": digest.hexdigest(),
                "truncated": size > byte_budget}

    def write(self, path: str, body: str, *, expected_etag: str | None = None) -> dict:
        if not isinstance(body, str):
            raise ValueError("body must be a string")
        data = body.encode("utf-8")
        if len(data) > 1_048_576:
            raise ValueError("body exceeds 1048576 bytes")
        target = self._document(path, must_exist=False)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._lock(target):
            current = target.read_bytes() if target.exists() else None
            self._check_etag(current, expected_etag)
            self._atomic_write(target, data)
        return {"ref": self._ref(path), "bytes": len(data), "etag": etag(data)}

    def append(self, path: str, body: str, *, title: str | None = None,
               expected_etag: str | None = None) -> dict:
        target = self._document(path, must_exist=False)
        addition = body.strip()
        if not addition:
            raise ValueError("body must not be empty")
        if title:
            addition = f"## {title.strip()}\n\n{addition}"
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._lock(target):
            current = target.read_bytes() if target.exists() else b""
            self._check_etag(current if target.exists() else None, expected_etag)
            prefix = b"" if not current else (b"\n" if current.endswith(b"\n") else b"\n\n")
            data = current + prefix + addition.encode("utf-8") + b"\n"
            if len(data) > 4_194_304:
                raise ValueError("appended document exceeds 4194304 bytes")
            self._atomic_write(target, data)
        return {"ref": self._ref(path), "bytes": len(data), "etag": etag(data)}

    def _resolve(self, path: str, *, allow_missing: bool) -> Path:
        value = str(path or "").strip("/")
        parts = value.split("/") if value else []
        if any(part in {"", ".", ".."} or "\\" in part or "\x00" in part for part in parts):
            raise ValueError("invalid context path")
        root = self.root.resolve()
        raw_target = root.joinpath(*parts)
        probe = root
        for part in parts:
            probe /= part
            if probe.is_symlink():
                raise ValueError("context paths cannot contain symlinks")
        target = raw_target.resolve(strict=False)
        try:
            target.relative_to(root)
        except ValueError as error:
            raise ValueError("context path escapes storage root") from error
        if target.exists() and target.is_symlink():
            raise ValueError("context paths cannot be symlinks")
        if not allow_missing and not target.exists():
            raise FileNotFoundError(self._ref(value))
        return target

    def _document(self, path: str, *, must_exist: bool) -> Path:
        target = self._resolve(path, allow_missing=not must_exist)
        if not target.name or target.suffix.lower() not in _TEXT_SUFFIXES:
            raise ValueError("Context document must use .md, .txt, .yaml, .yml, or .json")
        if target.exists() and (not target.is_file() or target.is_symlink()):
            raise FileNotFoundError(self._ref(path))
        return target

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

    @staticmethod
    def _atomic_write(target: Path, data: bytes) -> None:
        descriptor, temporary = tempfile.mkstemp(prefix=".oc-context-", dir=target.parent)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    @staticmethod
    def _file_etag(target: Path) -> str:
        digest = hashlib.sha256()
        with target.open("rb") as stream:
            for chunk in iter(lambda: stream.read(131_072), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    @contextmanager
    def _lock(target: Path):
        digest = hashlib.sha256(target.name.encode("utf-8")).hexdigest()[:16]
        lock = target.parent / f".oc-context-lock-{digest}"
        with lock.open("a+b") as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


__all__ = ["ContextTree", "etag"]
