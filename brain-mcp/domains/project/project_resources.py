"""Project Authority Resource provider.

Structured ``project://`` reads are reflected from ``ProjectManager``. Project
document refs are parsed and resolved here, at the owner boundary; no global
Context registry or cross-authority reader participates.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

import _repo
import citizen_reflect as reflect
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


def _manager():
    from project.manager import ProjectManager, configure_ports
    configure_ports(project_record=_project_record,
                    project_document=ProjectDocumentResources().read_text)
    return ProjectManager


def templates():
    return reflect.resource_templates(_manager())


def list_(*, visibility="founder"):
    return reflect.resource_list(_manager(), visibility=visibility)


def read(uri: str, *, visibility="founder"):
    return reflect.read_uri(_manager(), uri, visibility=visibility)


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
    from project.manager import _rows
    return _rows()


__all__ = ["ProjectDocumentResources", "ResourceNotFound", "list_", "read", "templates"]
