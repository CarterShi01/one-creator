"""Project Authority Resource provider.

The compatibility module keeps the historical direct ``project://`` import
surface, but URI dispatch is explicit.  Production registration is owned by
``app/project_resources_api.py`` and uses ``oc_app`` repositories directly.
No Manager metadata or citizen reflection participates in either path.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit
import json
import os
import sys

import _repo
import disclosure_budget as BUDGET
import projects_registry as projects
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound

_FIELDS = ("slug", "board", "title", "category", "area", "description",
           "division", "exposure", "goals", "members")
class ProjectDocumentResources:
    def __init__(self, *, repo_root=None, project_reader=None):
        self.repo_root = Path(repo_root or _repo.REPO).resolve()
        self.project_reader = project_reader or projects.read

    def _root(self, project):
        if project == "one-creator":
            return self.repo_root
        row = self.project_reader(project) or {}
        root = row.get("local_workdir")
        if not root:
            raise ResourceNotFound(project)
        return Path(root).expanduser().resolve()

    @staticmethod
    def _path(root, relative):
        value = str(relative or "")
        if (not value or value.startswith("/") or ".." in value.split("/")
                or "?" in value or "#" in value):
            raise ResourceNotFound(value)
        candidate = (root / value).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as error:
            raise ResourceNotFound(value) from error
        if not candidate.is_file():
            raise ResourceNotFound(value)
        return candidate

    def read_text(self, project, path, *, byte_budget=BUDGET.DEFAULT_RESOURCE_BUDGET):
        try:
            body = self._path(self._root(str(project)), path).read_text(encoding="utf-8")
        except ResourceNotFound:
            raise
        except (OSError, UnicodeError) as error:
            raise ResourceNotFound(path) from error
        return BUDGET.trim_text(body, byte_budget)[0]

    def read(self, uri, *, byte_budget=BUDGET.DEFAULT_RESOURCE_BUDGET):
        parsed = urlsplit(str(uri or ""))
        if parsed.scheme != "repo" or not parsed.netloc or not parsed.path.lstrip("/"):
            raise ResourceNotFound(uri)
        text = self.read_text(parsed.netloc, parsed.path.lstrip("/"), byte_budget=byte_budget)
        return {"contents": [{
            "uri": uri, "mimeType": "text/plain", "text": text,
            "annotations": {"audience": ["user", "assistant"], "priority": 0.8},
        }]}


def templates():
    return [
        {"uriTemplate": "project://index", "name": "project-index",
         "title": "Project declaration index"},
        {"uriTemplate": "project://{project}", "name": "project-declaration",
         "title": "Project declaration"},
        {"uriTemplate": "project://{project}/context", "name": "project-context",
         "title": "Compiled Project context"},
        {"uriTemplate": "project://{project}/session", "name": "project-session",
         "title": "Compiled Project session"},
        {"uriTemplate": "repo://{project}/{path}", "name": "project-document",
         "title": "Project document", "mimeType": "text/plain"},
    ]


def list_(*, visibility="founder"):
    records = _visible_records(visibility)
    resources = [{"uri": "project://index", "name": "project-index",
                  "title": "Project declaration index"}]
    resources.extend({"uri": "project://%s" % row["slug"],
                      "name": "project-declaration",
                      "title": "项目声明 · %s" % (row.get("title") or row["slug"])}
                     for row in records if row.get("slug"))
    return {"resources": resources}


def read(uri: str, *, visibility="founder"):
    value = str(uri or "")
    if value == "project://index":
        records = [_project_record(row, visibility=visibility)
                   for row in _visible_records(visibility)]
        return _json_resource(value, {"count": len(records), "projects": records})
    parsed = urlsplit(value)
    if parsed.scheme != "project" or not parsed.netloc or parsed.path not in ("", "/"):
        raise ResourceNotFound(value)
    for row in _visible_records(visibility):
        if row.get("slug") == parsed.netloc:
            return _json_resource(value, _project_record(row, visibility=visibility))
    raise ResourceNotFound(value)


def _json_resource(uri, value):
    return {"contents": [{"uri": uri, "mimeType": "application/json",
                           "text": json.dumps(value, ensure_ascii=False, indent=2)}]}


def _project_record(project, *, visibility):
    """Constructive Project egress allowlist."""
    raw = {key: project.get(key) for key in _FIELDS if key in project}
    raw.setdefault("board", raw.get("slug"))
    raw["exposure"] = "public" if raw.get("exposure") == "public" else "private"
    if raw["exposure"] != "public" and visibility != "founder":
        raw.pop("description", None)
    if visibility != "founder":
        raw.pop("members", None)
    return raw


def _load_projects():
    """Compatibility read through the OC App Project repository only."""
    if _repo.REPO not in sys.path:
        sys.path.append(_repo.REPO)
    from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
    return [project.model_dump(mode="json") for project in
            ObjectDbProjectRepository(os.environ.get("OC_OBJECT_DB_PATH")).projects()]


def _visible_records(visibility):
    rows = _load_projects()
    if visibility == "founder":
        return rows
    return [row for row in rows if row.get("exposure") == "public"]


__all__ = ["ProjectDocumentResources", "ResourceNotFound", "list_", "read", "templates"]
