"""Explicitly configured Markdown/Git Vault adapter."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

from ..model import normalize_path, notebook_ref


INBOX = "inbox"
NOTE_KINDS = frozenset({"fleeting", "deposit", "idea"})
MAX_BODY = 20000


class NotebookUnavailable(RuntimeError):
    pass


class MarkdownGitNotebook:
    def __init__(self, root):
        if not root:
            raise NotebookUnavailable("OC_NOTEBOOK_DIR is not configured")
        selected = Path(root).expanduser()
        if not selected.is_absolute():
            raise NotebookUnavailable("Notebook Vault path must be absolute")
        self.root = selected.resolve()

    def _require_root(self):
        if not self.root.is_dir() or self.root.is_symlink():
            raise NotebookUnavailable("configured Notebook Vault is unavailable")

    def _path(self, relative, *, must_exist=False):
        normalized = normalize_path(relative)
        candidate = (self.root / normalized).resolve(strict=must_exist)
        try:
            candidate.relative_to(self.root)
        except ValueError as error:
            raise ValueError("Notebook path escapes Vault") from error
        if must_exist and candidate.is_symlink():
            raise ValueError("Notebook symlink is forbidden")
        return normalized, candidate

    def _files(self):
        self._require_root()
        return sorted(path for path in self.root.rglob("*.md")
                      if ".git" not in path.parts and path.is_file() and not path.is_symlink())

    def list_metadata(self, *, limit=300):
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be positive")
        rows = []
        files = self._files()
        for path in files[:limit]:
            relative = path.relative_to(self.root).as_posix()
            info = path.stat()
            rows.append({"ref": notebook_ref(relative), "path": relative,
                         "bytes": int(info.st_size), "mtime_ns": int(info.st_mtime_ns)})
        return {"entries": rows, "count": len(rows), "truncated": len(files) > limit}

    def search(self, query, *, limit=40):
        needle = str(query or "").strip().lower()
        if not needle:
            raise ValueError("query must not be empty")
        hits = []
        for path in self._files():
            try:
                with path.open(encoding="utf-8") as stream:
                    for line_number, line in enumerate(stream, 1):
                        if needle in line.lower():
                            hits.append({"path": path.relative_to(self.root).as_posix(),
                                         "line": line_number, "text": line.strip()[:300]})
                            if len(hits) >= limit:
                                return hits
            except (OSError, UnicodeError):
                continue
        return hits

    def read(self, path, *, byte_budget=20000):
        if type(byte_budget) is not int or byte_budget < 0:
            raise ValueError("byte_budget must be non-negative")
        relative, full = self._path(path, must_exist=True)
        with full.open("rb") as stream:
            kept = stream.read(byte_budget)
            more = stream.read(1)
        return {"ref": notebook_ref(relative), "path": relative,
                "body": kept.decode("utf-8"), "bytes": full.stat().st_size,
                "returned_bytes": len(kept), "truncated": bool(more)}

    @staticmethod
    def _safe_segment(value):
        cleaned = "".join(ch for ch in str(value or "") if ch.isalnum() or ch in "._-")
        cleaned = cleaned.strip("._-")[:40]
        return "" if not cleaned or set(cleaned) <= {"."} else cleaned

    @staticmethod
    def _yaml(value):
        text = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
        return '"' + text[:300] + '"'

    def capture(self, *, note_kind="fleeting", body="", title=None, source_ref=None,
                author=None, inbox_scope="", origin="cockpit", context_view=None,
                context_selection=None):
        self._require_root()
        if note_kind not in NOTE_KINDS:
            raise ValueError("unknown note_kind")
        text = str(body or "").strip()
        if not text or len(text) > MAX_BODY:
            raise ValueError("Notebook body is empty or too large")
        if note_kind == "deposit" and not str(source_ref or "").strip():
            raise ValueError("deposit requires source_ref")
        segments = [INBOX]
        for raw in str(inbox_scope or "").split("/"):
            if not raw:
                continue
            segment = self._safe_segment(raw)
            if not segment:
                raise ValueError("invalid inbox_scope")
            segments.append(segment)
            if len(segments) > 3:
                raise ValueError("inbox_scope too deep")
        target = self.root.joinpath(*segments)
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        lines = ["---", "kind: %s" % note_kind, "created: %s" % stamp]
        for key, value in (("title", title), ("origin", origin), ("author", author),
                           ("source", source_ref)):
            if value:
                lines.append("%s: %s" % (key, self._yaml(value)))
        if context_view or context_selection:
            lines.append("context: { view: %s, selection: %s }" %
                         (self._yaml(context_view or ""), self._yaml(context_selection or "")))
        lines.extend(["status: inbox", "---", "", text, ""])
        payload = "\n".join(lines)
        for attempt in range(100):
            name = "%s-%s%s.md" % (stamp, note_kind, "" if attempt == 0 else "-%d" % attempt)
            full = target / name
            try:
                with full.open("x", encoding="utf-8") as stream:
                    stream.write(payload)
                relative = full.relative_to(self.root).as_posix()
                return {"ref": notebook_ref(relative), "path": relative,
                        "bytes": len(text.encode("utf-8")), "note_kind": note_kind}
            except FileExistsError:
                continue
        raise RuntimeError("too many Notebook captures in one second")
