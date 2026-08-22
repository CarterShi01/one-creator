"""WorkItem Authority Resource provider.

The WorkItem owner parses and resolves ``work://`` and ``artifact://`` refs.
Artifact payloads expose explicit refs without reading another Authority's body;
clients resolve each ref through that Authority's MCP Resource.
"""
from __future__ import annotations

from pathlib import Path

import yaml

import _repo
import disclosure_budget as BUDGET
import object_scope
import resource_contract as RESOURCE
import storage_port
from workitem_object_store import WorkItemObjectStore

ResourceNotFound = RESOURCE.ResourceNotFound

_RESOLVE = None


def configure_resolver(resolve):
    """Composition root injects the shared-storage ref resolver.

    WorkItem owns ref parsing and disclosure, but it must not import Memory's
    physical-layout adapter.  A missing external Authority stays loud.
    """
    global _RESOLVE
    if not callable(resolve):
        raise TypeError("WorkItem Resource resolver must be callable")
    _RESOLVE = resolve


class WorkItemBodyResources:
    def __init__(self, *, workitems=None, authorize=None, resolve=None):
        self.workitems = workitems
        self.authorize = authorize or (
            lambda project: object_scope.require_project(storage_port.principal(), project))
        self.resolve = resolve or _RESOLVE

    def _resolve(self, uri):
        if self.resolve is None:
            raise RESOURCE.ResourceSurfaceUnavailable(
                "WorkItem external Resource resolver is unavailable")
        return self.resolve(uri)

    def _store(self):
        if self.workitems is None:
            self.workitems = WorkItemObjectStore()
        return self.workitems

    @staticmethod
    def _path(project, path):
        project = str(project or "")
        path = str(path or "").strip("/")
        if (not project or not path or ".." in path.split("/")
                or "?" in path or "#" in path):
            raise ResourceNotFound(path)
        return "work://%s/%s" % (project, path)

    def work_unit(self, project, path, visibility="scoped",
                  *, byte_budget=BUDGET.DEFAULT_RESOURCE_BUDGET):
        del visibility
        try:
            self.authorize(project)
            uri = self._path(project, path)
            resolved = self._resolve(uri)
            if resolved is None:
                raise ResourceNotFound(uri)
            target = Path(resolved)
            if target.is_dir():
                names = sorted(
                    item.relative_to(target).as_posix()
                    for item in target.rglob("*") if item.is_file())
                body = "\n".join(names)
            elif target.is_file():
                body = target.read_text(encoding="utf-8")
            else:
                raise ResourceNotFound(uri)
            return BUDGET.trim_text(body, byte_budget)[0]
        except ResourceNotFound:
            raise
        except (KeyError, LookupError, PermissionError, OSError, UnicodeError, ValueError) as error:
            raise ResourceNotFound("work://%s/%s" % (project, path)) from error

    def artifact(self, workitem, artifact, visibility="scoped"):
        del visibility
        workitem = str(workitem or "")
        artifact = str(artifact or "")
        from oc_app.domains.workitem.models import artifact_id_pattern, artifact_index_errors, make_workitem_ref, workitem_id_pattern
        if (not workitem_id_pattern().fullmatch(workitem)
                or not artifact_id_pattern().fullmatch(artifact)):
            raise ResourceNotFound("artifact://%s/%s" % (workitem, artifact))
        try:
            manifest = self._store().get_by_id(workitem)
            project_ref = manifest.get("project_ref") or ""
            project = project_ref.removeprefix("project://")
            self.authorize(project)
            if manifest.get("status") != "accepted":
                raise ResourceNotFound(workitem)
            index_ref = manifest.get("artifact_index_ref")
            if not isinstance(index_ref, str) or not index_ref.startswith("work://%s/" % project):
                raise ResourceNotFound(workitem)
            index_path = self._resolve(index_ref)
            if index_path is None:
                raise ResourceNotFound(index_ref)
            document = yaml.safe_load(Path(index_path).read_text(encoding="utf-8")) or {}
            if artifact_index_errors(document):
                raise ResourceNotFound(index_ref)
            expected_ref = make_workitem_ref(project_ref, workitem)
            if document.get("workitem_ref") != expected_ref:
                raise ResourceNotFound(index_ref)
            item = next((row for row in document.get("artifacts") or ()
                         if row.get("artifact_id") == artifact), None)
            if item is None:
                raise ResourceNotFound(artifact)
            return {
                "workitem_ref": expected_ref,
                "project_ref": project_ref,
                "artifact_id": item.get("artifact_id"),
                "title": item.get("title"),
                "summary": item.get("summary"),
                "producer_card_ref": item.get("producer_card_ref"),
                "producer_role_ref": item.get("producer_role_ref"),
                "refs": list(item.get("refs") or ()),
                "verified_by_refs": list(item.get("verified_by_refs") or ()),
            }
        except ResourceNotFound:
            raise
        except (KeyError, LookupError, PermissionError, OSError, UnicodeError,
                ValueError, yaml.YAMLError) as error:
            raise ResourceNotFound("artifact://%s/%s" % (workitem, artifact)) from error


def templates():
    return [
        {"uriTemplate": "work://{project}/{path}", "name": "work-unit", "mimeType": "text/plain"},
        {"uriTemplate": "artifact://{workitem}/{artifact}", "name": "workitem-artifact", "mimeType": "application/json"},
    ]


def list_(*, visibility="scoped"):
    del visibility
    return {"resources": []}


def read(uri: str, *, visibility="scoped"):
    text = str(uri or "")
    surface = WorkItemBodyResources()
    if text.startswith("work://"):
        parts = text[len("work://"):].split("/", 1)
        if len(parts) == 2:
            body = surface.work_unit(parts[0], parts[1], visibility=visibility)
            return {"contents": [{"uri": text, "mimeType": "text/plain", "text": body}]}
    if text.startswith("artifact://"):
        parts = text[len("artifact://"):].split("/", 1)
        if len(parts) == 2:
            body = surface.artifact(parts[0], parts[1], visibility=visibility)
            import json
            return {"contents": [{"uri": text, "mimeType": "application/json",
                                   "text": json.dumps(body, ensure_ascii=False)}]}
    raise ResourceNotFound(uri)


__all__ = ["ResourceNotFound", "WorkItemBodyResources", "configure_resolver",
           "list_", "read", "templates"]
