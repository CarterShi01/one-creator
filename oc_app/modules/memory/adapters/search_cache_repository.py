"""Storage-backed derived search and disposable WorkUnit cache adapters.

Markdown under the Storage catalog remains authoritative.  The optional ``bm``
command is only an index; an unavailable/broken derived view falls back to the
deterministic file scan.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import yaml

from storage.api import StorageCatalog

from ..domain import parse_memory_ref


class StorageMemorySearchRepository:
    def __init__(self, catalog: StorageCatalog, *, binary: str | None = None) -> None:
        self._catalog = catalog
        self._binary = binary or os.environ.get("OC_BM_BINARY") or "bm"

    def search(self, query: str, projects: list[str], *, limit: int = 20) -> list[dict]:
        needle = str(query or "").strip()
        selected = [parse_memory_ref(f"memory://project/{project}").name for project in projects]
        if not needle or limit <= 0 or not selected:
            return []
        if self._indexed_enabled():
            indexed = self._indexed_search(needle, selected, limit)
            if indexed is not None:
                return indexed
        return self._filesystem_search(needle, selected, limit)

    def _indexed_enabled(self) -> bool:
        if os.environ.get("OC_MEMORY_ENGINE") == "fs":
            return False
        try:
            return subprocess.run([self._binary, "--version"], capture_output=True,
                                  text=True, timeout=20).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def _indexed_search(self, query: str, projects: list[str], limit: int) -> list[dict] | None:
        try:
            done = subprocess.run([self._binary, "tool", "search-notes", query],
                                  capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if done.returncode != 0:
            hits = self._filesystem_search(query, projects, limit)
            for hit in hits:
                hit["degraded"] = True
            return hits
        try:
            payload = json.loads(done.stdout or "{}")
        except (TypeError, ValueError):
            return []
        allowed, hits = set(projects), []
        for row in payload.get("results") or []:
            relative = str(row.get("file_path") or "").replace("\\", "/")
            project = relative.split("/", 1)[0] if "/" in relative else ""
            if project not in allowed:
                continue
            hits.append({"project": project, "path": relative,
                         "ref": f"work://{relative}",
                         "excerpt": str(row.get("matched_chunk") or row.get("content") or "")[:240],
                         "owner": ""})
            if len(hits) >= limit:
                break
        return hits

    def _filesystem_search(self, query: str, projects: list[str], limit: int) -> list[dict]:
        needle, hits = query.lower(), []
        for project in projects:
            for path, relative in self._documents(project):
                try:
                    text = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                position = text.lower().find(needle)
                if position < 0:
                    continue
                start = max(0, position - 80)
                hits.append({"project": project, "path": relative,
                             "ref": f"work://{project}/{relative}",
                             "excerpt": text[start:position + 160].replace("\n", " "),
                             "owner": self._owner(path)})
                if len(hits) >= limit * 4:
                    break
        return hits[:limit]

    def _documents(self, project: str):
        roots = (self._catalog.location("project.memory", project=project).path,)
        seen: set[Path] = set()
        for root in roots:
            if not root.is_dir() or root.is_symlink():
                continue
            for path in sorted(root.rglob("*")):
                if not path.is_file() or path.is_symlink():
                    continue
                if path.suffix != ".md":
                    continue
                real = path.resolve()
                if real in seen:
                    continue
                seen.add(real)
                yield path, path.relative_to(root).as_posix()

    @staticmethod
    def _owner(path: Path) -> str:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        if not text.startswith("---\n"):
            return ""
        end = text.find("\n---", 4)
        if end < 0:
            return ""
        try:
            front = yaml.safe_load(text[4:end])
        except yaml.YAMLError:
            return ""
        return str(front.get("owner") or "") if isinstance(front, dict) else ""
