"""Lazy, path-safe Markdown/Git Notebook adapter."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any
from storage import DirectoryBoundary, FileStore

from ..domain.refs import normalize_path, notebook_ref


class NotebookUnavailable(RuntimeError): pass


class MarkdownGitNotebook:
    MAX_NOTE_BYTES = 1_000_000

    def __init__(self, root: str | None = None) -> None: self._configured_root = root
    @property
    def root(self) -> Path:
        value = self._configured_root if self._configured_root is not None else os.environ.get("OC_NOTEBOOK_DIR")
        if not value or not Path(value).is_absolute(): raise NotebookUnavailable("OC_NOTEBOOK_DIR must be an absolute Vault path")
        root = Path(value)
        try:
            DirectoryBoundary(root)
        except FileNotFoundError as error:
            raise NotebookUnavailable("configured Notebook Vault is unavailable") from error
        return root
    def _path(self, relative: str, exists: bool = False) -> tuple[str, Path]:
        normalized, root = normalize_path(relative), self.root
        # Native path is descriptive only. Every I/O below uses FileStore.
        if exists:
            FileStore(root).stat(normalized, hash_content=False)
        return normalized, root / normalized
    def _files(self) -> list[Path]:
        root = self.root
        files, found = FileStore(root), []
        def walk(relative=""):
            for row in files.list(relative):
                if row["name"] in {".git", ".trash"}:
                    continue
                if row["kind"] == "directory":
                    walk(row["path"])
                elif row["path"].endswith(".md"):
                    found.append(root / row["path"])
        walk()
        return sorted(found)

    @staticmethod
    def _body(value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Notebook body must be text")
        if len(value.encode("utf-8")) > MarkdownGitNotebook.MAX_NOTE_BYTES:
            raise ValueError("Notebook body exceeds 1 MB")
        return value

    def _result(self, relative: str, path: Path) -> dict:
        info = FileStore(self.root).stat(relative, hash_content=False)
        return {
            "ref": notebook_ref(relative), "path": relative,
            "bytes": info["size"], "mtime_ns": info["mtime_ns"],
        }
    def list_metadata(self, *, limit: int = 300) -> dict:
        if type(limit) is not int or limit < 1: raise ValueError("limit must be positive")
        files, root = self._files(), self.root
        rows = [self._result(path.relative_to(root).as_posix(), path) for path in files[:limit]]
        return {"entries": rows, "count": len(rows), "truncated": len(files) > limit}
    def search(self, query: str, *, limit: int = 40) -> list[dict]:
        needle = str(query or "").strip().lower()
        if not needle: raise ValueError("query must not be empty")
        hits, root = [], self.root
        for path in self._files():
            try:
                with FileStore(root).stream(path.relative_to(root).as_posix()) as stream:
                    body = stream.read().decode("utf-8")
                for line, text in enumerate(body.splitlines(), 1):
                    if needle in text.lower():
                        hits.append({"path": path.relative_to(root).as_posix(), "line": line, "text": text.strip()[:300]})
                        if len(hits) >= limit: return hits
            except (OSError, UnicodeError): continue
        return hits
    def read(self, path: str, *, byte_budget: int = 20_000) -> dict:
        if type(byte_budget) is not int or byte_budget < 0: raise ValueError("byte_budget must be non-negative")
        relative, full = self._path(path, True)
        with FileStore(self.root).stream(relative) as stream:
            kept, more = stream.read(byte_budget), stream.read(1)
            info = os.fstat(stream.fileno())
        result = {"ref": notebook_ref(relative), "path": relative,
                  "bytes": info.st_size, "mtime_ns": info.st_mtime_ns}
        return {**result, "body": kept.decode("utf-8"), "returned_bytes": len(kept), "truncated": bool(more)}

    def create(self, path: str, body: str) -> dict:
        relative, full = self._path(path)
        payload = self._body(body)
        FileStore(self.root).write(relative, payload.encode("utf-8"), create_only=True,
                                   max_bytes=self.MAX_NOTE_BYTES)
        return self._result(relative, full)

    def edit(self, path: str, old_text: str, new_text: str,
             *, expected_mtime_ns: int | None = None) -> dict:
        relative, full = self._path(path, True)
        if not isinstance(old_text, str) or not old_text:
            raise ValueError("old_text must not be empty")
        files = FileStore(self.root)
        with files.locked():
            row = files.read(relative, byte_budget=self.MAX_NOTE_BYTES + 1)
            if row["size"] > self.MAX_NOTE_BYTES:
                raise ValueError("Notebook body exceeds 1 MB")
            before = row["data"].decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
            self._body(before)
            if before.count(old_text) != 1:
                raise ValueError("old_text must match exactly once")
            after = self._body(before.replace(old_text, self._body(new_text), 1))
            files.write(relative, after.encode("utf-8"), expected_etag=row["etag"],
                        expected_mtime_ns=expected_mtime_ns, max_bytes=self.MAX_NOTE_BYTES)
        return self._result(relative, full)

    def move(self, path: str, destination: str,
             *, expected_mtime_ns: int | None = None) -> dict:
        source_relative, source = self._path(path, True)
        destination_relative, target = self._path(destination)
        FileStore(self.root).move(source_relative, destination_relative,
                                  expected_mtime_ns=expected_mtime_ns)
        return {
            **self._result(destination_relative, target),
            "previous_ref": notebook_ref(source_relative),
            "previous_path": source_relative,
        }

    def delete(self, path: str, *, expected_mtime_ns: int | None = None) -> dict:
        relative, full = self._path(path, True)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        trash_relative = f".trash/{stamp}/{relative}"
        trash_relative, target = self._path(trash_relative)
        FileStore(self.root).move(relative, trash_relative,
                                  expected_mtime_ns=expected_mtime_ns)
        return {
            "ref": notebook_ref(relative), "path": relative,
            "deleted": True, "recoverable": True,
            "trash_path": trash_relative,
        }
    def capture(self, *, note_kind: str = "fleeting", body: str = "", title: str | None = None, source_ref: str | None = None, author: str | None = None, inbox_scope: str = "", origin: str = "cockpit", context_view: str | None = None, context_selection: str | None = None) -> dict:
        if note_kind not in {"fleeting", "deposit", "idea"}: raise ValueError("unknown note_kind")
        text = str(body or "").strip()
        if not text or len(text) > 20_000: raise ValueError("Notebook body is empty or too large")
        if note_kind == "deposit" and not str(source_ref or "").strip(): raise ValueError("deposit requires source_ref")
        segments = ["inbox"]
        for raw in str(inbox_scope or "").split("/"):
            if raw:
                value = "".join(char for char in raw if char.isalnum() or char in "._-").strip("._-")[:40]
                if not value or set(value) <= {"."} or len(segments) >= 3: raise ValueError("invalid inbox_scope")
                segments.append(value)
        target = self.root.joinpath(*segments)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        quote = lambda value: '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")[:300] + '"'
        lines = ["---", f"kind: {note_kind}", f"created: {stamp}"] + [f"{key}: {quote(value)}" for key, value in (("title", title), ("origin", origin), ("author", author), ("source", source_ref)) if value]
        if context_view or context_selection: lines.append(f"context: {{ view: {quote(context_view or '')}, selection: {quote(context_selection or '')} }}")
        payload = "\n".join(lines + ["status: inbox", "---", "", text, ""])
        for index in range(100):
            path = target / f"{stamp}-{note_kind}{'' if index == 0 else '-' + str(index)}.md"
            try:
                relative = path.relative_to(self.root).as_posix()
                FileStore(self.root).write(relative, payload.encode("utf-8"), create_only=True,
                                           max_bytes=self.MAX_NOTE_BYTES)
                return {**self._result(relative, path), "note_kind": note_kind}
            except FileExistsError: continue
        raise RuntimeError("too many Notebook captures in one second")
