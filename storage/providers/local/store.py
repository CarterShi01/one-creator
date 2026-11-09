"""Bounded local content storage over OC's existing POSIX file capability.

This is the base Personal provider: no model, vector database, network service,
or external credentials. It exposes the file-store surface consumed by the
Project/Task adapters without requiring a model or external service.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from storage.adapters.filesystem import DirectoryBoundary, normalize_relative_path
from storage.files import (FileConflict, FileTooLarge, FileStore as PosixFileStore,
                           rename_noreplace_at)

if os.name == "nt":
    from storage.providers.local.windows_files import WindowsFileStore as FileStore
else:
    FileStore = PosixFileStore

MAX_FILE_BYTES = 8 * 1024 * 1024
_MAX_SEARCH_NODES = 10_000
_MAX_SEARCH_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class LocalContentConfig:
    root: Path
    root_uri: str = "local://content"
    max_file_bytes: int = MAX_FILE_BYTES

    def validate(self) -> "LocalContentConfig":
        if not self.root.is_absolute() or self.root == Path("/") or ".." in self.root.parts:
            raise ValueError("local content root must be an absolute non-root path")
        if self.root_uri != "local://content":
            raise ValueError("local content URI authority is fixed")
        if type(self.max_file_bytes) is not int or not 1 <= self.max_file_bytes <= MAX_FILE_BYTES:
            raise ValueError("local content file limit is invalid")
        return self

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "LocalContentConfig":
        values = os.environ if env is None else env
        configured = values.get("OC_LOCAL_CONTENT_ROOT")
        if configured:
            root = Path(configured)
        else:
            storage_root = values.get("OC_STORAGE_ROOT")
            if not storage_root:
                raise ValueError("OC_STORAGE_ROOT is required for local content")
            root = Path(storage_root) / "content"
        return cls(root=root).validate()


class LocalContentStore:
    """One local, lock-coordinated content tree with bounded text search."""

    search_mode = "text"

    def __init__(self, config: LocalContentConfig, prefix: str = "") -> None:
        self.config = config.validate()
        self.prefix = normalize_relative_path(prefix, allow_root=True)
        scoped_root = self.config.root / self.prefix if self.prefix else self.config.root
        self._root_files = FileStore(self.config.root)
        self._files = FileStore(scoped_root, lock_root=self.config.root)

    @property
    def max_file_bytes(self) -> int:
        return self.config.max_file_bytes

    def scope(self, relative: str) -> "LocalContentStore":
        relative = normalize_relative_path(relative)
        prefix = "/".join(part for part in (self.prefix, relative) if part)
        return LocalContentStore(self.config, prefix)

    def initialize(self) -> None:
        self._root_files.initialize()

    def require_ready(self) -> None:
        try:
            row = self._root_files.stat("", hash_content=False)
        except (FileNotFoundError, OSError) as error:
            raise RuntimeError("local content root is not initialized") from error
        if row["kind"] != "directory":
            raise RuntimeError("local content root is not a directory")

    @contextmanager
    def locked(self, create: bool = False, shared: bool = False):
        with self._root_files.locked(create=create, shared=shared):
            yield

    def stat(self, path: str, hash_content: bool = True) -> dict[str, Any]:
        return self._files.stat(path, hash_content=hash_content)

    def read(self, path: str, byte_budget: int = MAX_FILE_BYTES) -> dict[str, Any]:
        return self._files.read(path, byte_budget=byte_budget)

    def list(
        self,
        path: str = "",
        hash_content: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        if type(limit) is not int or not 1 <= limit <= _MAX_SEARCH_NODES:
            raise ValueError("limit must be an integer between 1 and 10000")
        return self._files.list(path, hash_content=hash_content, limit=limit)

    def mkdir(self, path: str) -> dict[str, Any]:
        self._files.mkdir(path)
        return self._files.stat(path, hash_content=False)

    def write(
        self,
        path: str,
        data: bytes,
        expected_etag: str | None = None,
        create_only: bool = False,
        max_bytes: int | None = None,
    ) -> dict[str, Any]:
        if not isinstance(data, bytes):
            raise TypeError("data must be bytes; encoding belongs to the owner")
        maximum = self.max_file_bytes if max_bytes is None else min(self.max_file_bytes, max_bytes)
        if len(data) > maximum:
            raise FileTooLarge("file exceeds local content limit (at most 8 MiB)")
        relative = normalize_relative_path(path)
        row = self._files.write(
            relative,
            data,
            expected_etag=expected_etag,
            create_only=create_only,
            max_bytes=maximum,
        )
        return {"path": relative, "name": relative.rsplit("/", 1)[-1], "kind": "file", **row}

    def _full(self, path: str) -> str:
        relative = normalize_relative_path(path)
        return "/".join(part for part in (self.prefix, relative) if part)

    def move(
        self,
        source: str,
        target: str,
        expected_etag: str | None = None,
    ) -> dict[str, Any]:
        source, target = normalize_relative_path(source), normalize_relative_path(target)
        if source == target or target.startswith(source + "/") or source.startswith(target + "/"):
            raise ValueError("move paths must be disjoint")
        current = self.stat(source, hash_content=expected_etag is not None)
        if expected_etag is not None and current.get("etag") != expected_etag:
            raise FileConflict("file revision mismatch")
        if current["kind"] == "file" or os.name == "nt":
            return self._files.move(source, target, expected_etag=expected_etag)
        full_source, full_target = self._full(source), self._full(target)
        boundary = DirectoryBoundary(self.config.root)
        with self.locked():
            with (
                boundary.open_parent(full_source) as (source_fd, source_name),
                boundary.open_parent(full_target, create=True) as (target_fd, target_name),
            ):
                rename_noreplace_at(source_fd, source_name, target_fd, target_name)
                boundary.fsync_dir(target_fd)
                if source_fd != target_fd:
                    boundary.fsync_dir(source_fd)
        return self.stat(target, hash_content=False)

    def delete(
        self,
        path: str,
        expected_etag: str | None = None,
        recursive: bool = False,
    ) -> None:
        relative = normalize_relative_path(path)
        row = self.stat(relative, hash_content=expected_etag is not None)
        if expected_etag is not None and row.get("etag") != expected_etag:
            raise FileConflict("file revision mismatch")
        if row["kind"] == "file":
            self._files.delete(relative, expected_etag=expected_etag)
            return
        if not recursive:
            raise IsADirectoryError("recursive=True is required for a directory")
        children = self.list(relative, hash_content=False, limit=_MAX_SEARCH_NODES)
        if len(children) == _MAX_SEARCH_NODES:
            raise FileTooLarge("local content delete exceeds 9999 children")
        for child in children:
            self.delete(child["path"], recursive=True)
        if os.name == "nt":
            self._files.delete(relative)
            return
        full = self._full(relative)
        boundary = DirectoryBoundary(self.config.root)
        with self.locked():
            with boundary.open_parent(full) as (parent_fd, name):
                os.rmdir(name, dir_fd=parent_fd)
                boundary.fsync_dir(parent_fd)

    def find(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Return bounded case-insensitive text hits; no vector/model dependency."""
        if not self.prefix or any(part.startswith(".") for part in self.prefix.split("/")):
            raise ValueError("find requires a visible non-root scope")
        if (
            not isinstance(query, str)
            or not query.strip()
            or len(query) > 2000
            or any(ord(character) < 32 for character in query)
        ):
            raise ValueError("query must contain 1..2000 characters without control characters")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        needle = query.strip().casefold()
        todo, hits, nodes, total = [""], [], 0, 0
        with self.locked(shared=True):
            while todo and nodes < _MAX_SEARCH_NODES and total <= _MAX_SEARCH_BYTES:
                current = todo.pop()
                try:
                    rows = self.list(current, hash_content=False, limit=_MAX_SEARCH_NODES)
                except FileNotFoundError:
                    continue
                for row in rows:
                    nodes += 1
                    if nodes > _MAX_SEARCH_NODES:
                        break
                    if row["kind"] == "directory":
                        if not row["name"].startswith("."):
                            todo.append(row["path"])
                        continue
                    if any(part.startswith(".") for part in row["path"].split("/")):
                        continue
                    read = self.read(row["path"], byte_budget=self.max_file_bytes)
                    total += read["size"]
                    if read["truncated"] or total > _MAX_SEARCH_BYTES:
                        continue
                    text = read["data"].decode("utf-8", errors="ignore")
                    folded = text.casefold()
                    index = folded.find(needle)
                    if index < 0:
                        continue
                    start, end = max(0, index - 160), min(len(text), index + len(needle) + 320)
                    uri = f"{self.config.root_uri}/{self.prefix}/{row['path']}"
                    hits.append({
                        "uri": uri,
                        "abstract": text[start:end],
                        "score": float(1 + folded.count(needle)),
                    })
        return sorted(hits, key=lambda item: (-item["score"], item["uri"]))[:limit]


__all__ = ["LocalContentConfig", "LocalContentStore", "MAX_FILE_BYTES"]
