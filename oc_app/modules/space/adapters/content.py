"""The space folder over the shared local content root (``<root>/content/``)."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from typing import Any


def _modified(row: dict[str, Any]) -> str | None:
    value = row.get("mtime_ns")
    if not isinstance(value, int):
        return None
    moment = datetime.fromtimestamp(value / 1_000_000_000, tz=timezone.utc)
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


class ContentSpaceFolder:
    """Read-only physical projection of the content root; owners perform writes."""

    def __init__(self, store: Any, history: Any, *, local: bool | None = None) -> None:
        if store.prefix:
            raise ValueError("The space folder requires the shared root Store")
        self.store = store
        self.files = store.scope("content")
        self.history = history
        self._local = (os.environ.get("OC_SPACE_FOLDER_LOCAL") == "1") if local is None else local

    def local_path(self) -> str | None:
        root = getattr(getattr(self.store, "config", None), "root", None)
        return str(root / "content") if self._local and root is not None else None

    def watch_path(self) -> str | None:
        root = getattr(getattr(self.store, "config", None), "root", None)
        return str(root / "content") if root is not None else None

    def list(self, path: str) -> list[dict[str, Any]]:
        try:
            rows = self.files.list(path, hash_content=False, limit=10000)
        except FileNotFoundError:
            return []
        except NotADirectoryError:
            raise ValueError("not a folder") from None
        return [{"name": row["name"], "kind": "dir" if row["kind"] == "directory" else "file",
                 "size": row.get("size") if row["kind"] == "file" else None,
                 "modified_at": _modified(row)}
                for row in sorted(rows, key=lambda r: (r["kind"] != "directory", r["name"]))]

    def stat(self, path: str) -> dict[str, Any]:
        row = self.files.stat(path, hash_content=True)
        return {"kind": "dir" if row["kind"] == "directory" else "file", "size": row.get("size"),
                "etag": row.get("etag"), "modified_at": _modified(row)}

    def read(self, path: str, *, byte_budget: int) -> dict[str, Any]:
        row = self.files.read(path, byte_budget=byte_budget)
        return {"data": bytes(row["data"]), "size": row["size"], "truncated": row["truncated"],
                "etag": row["etag"]}

    def walk(self, path: str, *, hidden: bool = False) -> list[str]:
        """Every file below ``path`` (relative to the space root), sorted."""
        result: list[str] = []
        todo = [path]
        while todo:
            current = todo.pop()
            try:
                rows = self.files.list(current, hash_content=False, limit=10000)
            except (FileNotFoundError, NotADirectoryError):
                continue
            for row in rows:
                if row["name"].startswith(".") and not hidden:
                    continue
                child = f"{current}/{row['name']}" if current else row["name"]
                if row["kind"] == "directory":
                    todo.append(child)
                else:
                    result.append(child)
        return sorted(result)


__all__ = ["ContentSpaceFolder"]
