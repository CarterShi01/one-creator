"""Filesystem adapter for Team declaration drafts."""

from __future__ import annotations

import json

from storage.api import root


class JsonDraftRepository:
    @staticmethod
    def _path():
        return root(required=True) / "system" / "team-drafts.json"

    def rows(self) -> list[dict]:
        path = self._path()
        if not path.is_file():
            return []
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, list) else []

    def save(self, rows: list[dict]) -> None:
        path = self._path(); path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)


__all__ = ["JsonDraftRepository"]
