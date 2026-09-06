"""Lazy, path-safe Markdown/Git Notebook adapter."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
import shutil
from typing import Any

from ..domain.refs import normalize_path, notebook_ref


class NotebookUnavailable(RuntimeError): pass


class MarkdownGitNotebook:
    MAX_NOTE_BYTES = 1_000_000

    def __init__(self, root: str | None = None) -> None: self._configured_root = root
    @property
    def root(self) -> Path:
        value = self._configured_root if self._configured_root is not None else os.environ.get("OC_NOTEBOOK_DIR")
        if not value or not Path(value).is_absolute(): raise NotebookUnavailable("OC_NOTEBOOK_DIR must be an absolute Vault path")
        root = Path(value).expanduser().resolve()
        if not root.is_dir() or root.is_symlink(): raise NotebookUnavailable("configured Notebook Vault is unavailable")
        return root
    def _path(self, relative: str, exists: bool = False) -> tuple[str, Path]:
        normalized, root = normalize_path(relative), self.root; candidate = (root / normalized).resolve(strict=exists)
        try: candidate.relative_to(root)
        except ValueError as error: raise ValueError("Notebook path escapes Vault") from error
        if exists and candidate.is_symlink(): raise ValueError("Notebook symlink is forbidden")
        return normalized, candidate
    def _files(self) -> list[Path]:
        root = self.root
        return sorted(
            path for path in root.rglob("*.md")
            if not {".git", ".trash"}.intersection(path.relative_to(root).parts)
            and path.is_file() and not path.is_symlink()
        )

    @staticmethod
    def _body(value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Notebook body must be text")
        if len(value.encode("utf-8")) > MarkdownGitNotebook.MAX_NOTE_BYTES:
            raise ValueError("Notebook body exceeds 1 MB")
        return value

    @staticmethod
    def _expect_revision(path: Path, expected_mtime_ns: int | None) -> None:
        if expected_mtime_ns is None:
            return
        if type(expected_mtime_ns) is not int or expected_mtime_ns < 0:
            raise ValueError("expected_mtime_ns must be a non-negative integer")
        if path.stat().st_mtime_ns != expected_mtime_ns:
            raise RuntimeError("Notebook note changed since it was read")

    def _result(self, relative: str, path: Path) -> dict:
        stat = path.stat()
        return {
            "ref": notebook_ref(relative), "path": relative,
            "bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns,
        }
    def list_metadata(self, *, limit: int = 300) -> dict:
        if type(limit) is not int or limit < 1: raise ValueError("limit must be positive")
        files, root = self._files(), self.root; rows = [{"ref": notebook_ref(path.relative_to(root).as_posix()), "path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size, "mtime_ns": path.stat().st_mtime_ns} for path in files[:limit]]
        return {"entries": rows, "count": len(rows), "truncated": len(files) > limit}
    def search(self, query: str, *, limit: int = 40) -> list[dict]:
        needle = str(query or "").strip().lower()
        if not needle: raise ValueError("query must not be empty")
        hits, root = [], self.root
        for path in self._files():
            try:
                for line, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                    if needle in text.lower():
                        hits.append({"path": path.relative_to(root).as_posix(), "line": line, "text": text.strip()[:300]})
                        if len(hits) >= limit: return hits
            except (OSError, UnicodeError): continue
        return hits
    def read(self, path: str, *, byte_budget: int = 20_000) -> dict:
        if type(byte_budget) is not int or byte_budget < 0: raise ValueError("byte_budget must be non-negative")
        relative, full = self._path(path, True)
        with full.open("rb") as stream: kept, more = stream.read(byte_budget), stream.read(1)
        result = self._result(relative, full)
        return {**result, "body": kept.decode("utf-8"), "returned_bytes": len(kept), "truncated": bool(more)}

    def create(self, path: str, body: str) -> dict:
        relative, full = self._path(path)
        payload = self._body(body)
        if full.exists():
            raise FileExistsError("Notebook note already exists")
        full.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Re-resolve after creating parents so a concurrently introduced
        # symlink cannot redirect the write outside the configured Vault.
        relative, full = self._path(relative)
        with full.open("x", encoding="utf-8", newline="") as stream:
            stream.write(payload)
        return self._result(relative, full)

    def edit(self, path: str, old_text: str, new_text: str,
             *, expected_mtime_ns: int | None = None) -> dict:
        relative, full = self._path(path, True)
        self._expect_revision(full, expected_mtime_ns)
        before = full.read_text(encoding="utf-8")
        if not isinstance(old_text, str) or not old_text:
            raise ValueError("old_text must not be empty")
        if before.count(old_text) != 1:
            raise ValueError("old_text must match exactly once")
        after = before.replace(old_text, self._body(new_text), 1)
        self._body(after)
        temporary = full.with_name(full.name + ".oc-edit.tmp")
        try:
            with temporary.open("x", encoding="utf-8", newline="") as stream:
                stream.write(after)
            os.replace(temporary, full)
        finally:
            temporary.unlink(missing_ok=True)
        return self._result(relative, full)

    def move(self, path: str, destination: str,
             *, expected_mtime_ns: int | None = None) -> dict:
        source_relative, source = self._path(path, True)
        self._expect_revision(source, expected_mtime_ns)
        destination_relative, target = self._path(destination)
        if target.exists():
            raise FileExistsError("Notebook destination already exists")
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        destination_relative, target = self._path(destination_relative)
        source.replace(target)
        return {
            **self._result(destination_relative, target),
            "previous_ref": notebook_ref(source_relative),
            "previous_path": source_relative,
        }

    def delete(self, path: str, *, expected_mtime_ns: int | None = None) -> dict:
        relative, full = self._path(path, True)
        self._expect_revision(full, expected_mtime_ns)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        trash_relative = f".trash/{stamp}/{relative}"
        trash_relative, target = self._path(trash_relative)
        if target.exists():
            raise FileExistsError("Notebook trash destination already exists")
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        trash_relative, target = self._path(trash_relative)
        shutil.move(str(full), str(target))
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
        target = self.root.joinpath(*segments); target.mkdir(mode=0o700, parents=True, exist_ok=True); stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        quote = lambda value: '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")[:300] + '"'
        lines = ["---", f"kind: {note_kind}", f"created: {stamp}"] + [f"{key}: {quote(value)}" for key, value in (("title", title), ("origin", origin), ("author", author), ("source", source_ref)) if value]
        if context_view or context_selection: lines.append(f"context: {{ view: {quote(context_view or '')}, selection: {quote(context_selection or '')} }}")
        payload = "\n".join(lines + ["status: inbox", "---", "", text, ""])
        for index in range(100):
            path = target / f"{stamp}-{note_kind}{'' if index == 0 else '-' + str(index)}.md"
            try:
                with path.open("x", encoding="utf-8") as stream:
                    stream.write(payload)
                relative = path.relative_to(self.root).as_posix()
                return {**self._result(relative, path), "note_kind": note_kind}
            except FileExistsError: continue
        raise RuntimeError("too many Notebook captures in one second")
