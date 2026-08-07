"""MCP Resource logic for Project declarations.

`project://` is the read side of the Project first-class object. It reads the
compiled declaration view, not per-hand materialization records, so commands get
the same identity/goal/area routing facts without learning local private paths.
"""
from __future__ import annotations

import json
import os
from urllib.parse import unquote

import _repo
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound

_FIELDS = ("slug", "board", "title", "category", "area", "description",
           "division", "exposure", "goals", "members")


def templates():
    return [
        {
            "uriTemplate": "project://index",
            "name": "project-index",
            "title": "Project declaration index",
            "mimeType": "application/json",
            "annotations": {"audience": ["assistant"], "priority": 0.8},
        },
        {
            "uriTemplate": "project://{project}",
            "name": "project-declaration",
            "title": "Project declaration",
            "mimeType": "application/json",
            "annotations": {"audience": ["assistant"], "priority": 0.8},
        },
    ]


def list_(*, visibility="founder"):
    resources = [{
        "uri": "project://index",
        "name": "project-index",
        "title": "项目声明索引",
        "mimeType": "application/json",
        "annotations": {"audience": ["assistant"], "priority": 0.8},
    }]
    for project in _visible_projects(visibility=visibility):
        slug = project.get("slug")
        if slug:
            resources.append({
                "uri": "project://%s" % slug,
                "name": "project-%s" % slug,
                "title": "项目声明 · %s" % (project.get("title") or slug),
                "mimeType": "application/json",
                "annotations": {"audience": ["assistant"], "priority": 0.8},
            })
    return {"resources": resources}


def read(uri: str, *, visibility="founder"):
    if uri == "project://index":
        projects = [_project_record(p, visibility=visibility)
                    for p in _visible_projects(visibility=visibility)]
        return _json(uri, {"count": len(projects), "projects": projects})

    slug = _project_slug(uri)
    if not slug:
        raise ResourceNotFound(uri)
    for project in _visible_projects(visibility=visibility):
        if project.get("slug") == slug:
            return _json(uri, _project_record(project, visibility=visibility))
    raise ResourceNotFound(uri)


def _visible_projects(*, visibility):
    projects = _load_projects()
    if visibility == "founder":
        return projects
    return [p for p in projects if p.get("exposure") == "public"]


def _project_record(project, *, visibility):
    raw = {k: project.get(k) for k in _FIELDS if k in project}
    raw.setdefault("board", raw.get("slug"))
    raw["exposure"] = "public" if raw.get("exposure") == "public" else "private"
    if raw["exposure"] != "public" and visibility != "founder":
        raw.pop("description", None)
    if visibility != "founder":
        raw.pop("members", None)
    return raw


def _load_projects():
    data = _load_view()
    return list(data.get("projects") or [])


def _load_view():
    path = os.environ.get("OC_PROJECT_DECL")
    if path:
        view = os.path.abspath(os.path.expanduser(path))
    else:
        view = os.path.join(_repo.REPO, "project", ".gen", "projects.v1.json")
    try:
        with open(view, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as exc:
        raise RuntimeError("project declaration view is unavailable: %s" % view) from exc


def _project_slug(uri):
    prefix = "project://"
    if not str(uri or "").startswith(prefix):
        return None
    rest = uri[len(prefix):]
    parts = [unquote(p) for p in rest.split("/") if p]
    if len(parts) != 1 or parts[0] == "index":
        return None
    return parts[0]


def _json(uri, payload):
    return {"contents": [{
        "uri": uri,
        "mimeType": "application/json",
        "text": json.dumps(payload, ensure_ascii=False, indent=2),
        "annotations": {"audience": ["assistant"], "priority": 0.8},
    }]}
