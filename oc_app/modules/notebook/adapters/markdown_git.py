"""Lazy, path-safe Markdown/Git Notebook adapter."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any

from ..domain.refs import normalize_path, notebook_ref


class NotebookUnavailable(RuntimeError): pass


class MarkdownGitNotebook:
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
        root = self.root; return sorted(path for path in root.rglob("*.md") if ".git" not in path.parts and path.is_file() and not path.is_symlink())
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
        return {"ref": notebook_ref(relative), "path": relative, "body": kept.decode("utf-8"), "bytes": full.stat().st_size, "returned_bytes": len(kept), "truncated": bool(more)}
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
                return {"ref": notebook_ref(relative), "path": relative, "bytes": len(text.encode()), "note_kind": note_kind}
            except FileExistsError: continue
        raise RuntimeError("too many Notebook captures in one second")
