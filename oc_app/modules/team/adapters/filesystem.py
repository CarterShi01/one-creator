"""Filesystem adapters for project Squad selection and Team drafts."""

from __future__ import annotations

import json
from collections.abc import Callable

import yaml

from oc_app.platform.persistence.atomic_file import file_lock, write_text
from storage.api import location, root

from ..domain.policies import EMPTY_SQUAD


class YamlSquadRepository:
    @staticmethod
    def _path(project: str) -> str:
        return str(location("project.squad", project=project).path)

    def get(self, project: str) -> dict:
        return self._read(project)

    def _read(self, project: str) -> dict:
        path = self._path(project)
        try:
            with open(path, encoding="utf-8") as stream:
                document = yaml.safe_load(stream) or {}
        except (OSError, yaml.YAMLError):
            document = {}
        enabled = document.get("enabled") if isinstance(document, dict) else {}
        enabled = enabled if isinstance(enabled, dict) else {}
        return {"project": project, "configured": bool(document),
                "enabled": {key: [str(value) for value in enabled.get(key, [])
                                  if str(value).strip()] for key in EMPTY_SQUAD}}

    def update(self, project: str, transform: Callable[[dict], dict]) -> dict:
        path = self._path(project)
        with file_lock(path + ".lock"):
            enabled = transform(self._read(project))
            write_text(path, "# OC project Team runtime selection\n" +
                       yaml.safe_dump({"enabled": enabled}, allow_unicode=True, sort_keys=True))
        return enabled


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


__all__ = ["JsonDraftRepository", "YamlSquadRepository"]
