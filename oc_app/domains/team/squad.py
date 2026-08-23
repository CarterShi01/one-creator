"""Project-scoped Team runtime selection, separate from role declarations."""
from __future__ import annotations

import builtins
from oc_app.persistence.atomic_file import file_lock, write_text
from storage.api import location

import yaml

KINDS = {"profile": "profiles", "skill": "skills", "mcp": "mcp", "cc-plugin": "plugins"}
EMPTY = {"profiles": [], "skills": [], "mcp": [], "plugins": []}


def _path(project: str) -> str:
    slug = str(project or "").strip().removeprefix("project://")
    if not slug or "/" in slug or ".." in slug:
        raise ValueError("invalid project slug")
    return str(location("project.squad", project=slug).path)


def get(project: str) -> dict:
    path = _path(project)
    try:
        with open(path, encoding="utf-8") as stream:
            doc = yaml.safe_load(stream) or {}
    except (OSError, yaml.YAMLError):
        doc = {}
    enabled = doc.get("enabled") if isinstance(doc, dict) else {}
    enabled = enabled if isinstance(enabled, dict) else {}
    return {"project": str(project).removeprefix("project://"), "configured": bool(doc),
            "enabled": {key: [str(value) for value in enabled.get(key, []) if str(value).strip()]
                        for key in EMPTY}}


def set(project: str, kind: str, enable: list[str] | None = None,
        disable: list[str] | None = None) -> dict:
    if kind not in KINDS:
        raise ValueError("invalid squad resource kind")
    path = _path(project)
    with file_lock(path + ".lock"):
        current = get(project)
        enabled = current["enabled"]
        key = KINDS[kind]
        values = builtins.set(enabled[key])
        values.update(str(value).strip() for value in (enable or []) if str(value).strip())
        values.difference_update(str(value).strip() for value in (disable or []) if str(value).strip())
        enabled[key] = sorted(values)
        write_text(path, "# OC project Team runtime selection\n" +
                   yaml.safe_dump({"enabled": enabled}, allow_unicode=True, sort_keys=True))
    return {"project": str(project).removeprefix("project://"), "kind": kind, "enabled": enabled}
