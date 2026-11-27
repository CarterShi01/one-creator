"""Read-only projection of existing Project Types and accepted Team Roles."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol


class ProjectCatalogPort(Protocol):
    def list_projects(self) -> dict: ...


class TeamCatalogPort(Protocol):
    def list_roster(self) -> dict: ...


_TYPE_KEY = re.compile(r"[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?")
_BUILTIN_TYPES = frozenset({"goal", "area"})
_VERSION_FIELDS = ("graph_id", "node_id", "revision", "generation_uuid",
                   "skill_node_ids", "reference")


def _version(role: dict | None) -> dict | None:
    value = role.get("graph_version") if role else None
    if value is None:
        return None
    if not isinstance(value, dict) or any(key not in value for key in _VERSION_FIELDS):
        raise RuntimeError("Team returned an incomplete graph version")
    return {key: value[key] for key in _VERSION_FIELDS}


@dataclass(slots=True)
class ProjectTypeCatalog:
    projects: ProjectCatalogPort
    team: TeamCatalogPort

    def list_catalog(self) -> dict:
        # Both owners enforce the current caller's visibility. A failed Team
        # authority is an error, not evidence that every Type has disappeared.
        project_rows = self.projects.list_projects()["projects"]
        roster = self.team.list_roster()["roles"]
        projects = [{
            "slug": row["slug"], "title": row.get("title") or row["slug"],
            "revision": row["revision"], "status": row["status"],
            "types": list(row.get("types") or []),
        } for row in project_rows]
        roles = {row["name"]: row for row in roster
                 if isinstance(row.get("name"), str) and _TYPE_KEY.fullmatch(row["name"])}
        in_use: dict[str, list[dict]] = {}
        for project in projects:
            for key in project["types"]:
                in_use.setdefault(key, []).append(project)
        entries = []
        for key in sorted(roles.keys() | in_use.keys()):
            role = roles.get(key)
            origin = (role.get("origin") or "builtin") if role else "missing"
            usage = ("builtin-type" if key in _BUILTIN_TYPES and origin == "builtin"
                     else "in-use" if key in in_use else "role-candidate")
            entries.append({
                "key": key, "title": (role.get("title") or key) if role else key,
                "description": str(role.get("description") or "") if role else "",
                "role_ref": f"team/{key}", "origin": origin,
                "status": "resolved" if role else "missing", "usage": usage,
                "graph_version": _version(role),
                "skills": list(role.get("skills") or []) if role else [],
                "compatible_harnesses": list(role.get("compatible_harnesses") or []) if role else [],
                "projects": sorted(in_use.get(key, []), key=lambda row: row["slug"]),
            })
        return {"schema": "oc.project-types/1", "entries": entries,
                "projects": sorted(projects, key=lambda row: row["slug"])}


__all__ = ["ProjectTypeCatalog"]
