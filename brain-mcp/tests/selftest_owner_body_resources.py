#!/usr/bin/env python3
"""Owner Resource tests for Project documents, Work Units, and Artifacts."""
from __future__ import annotations

import os
import sys
import tempfile
import asyncio
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, os.fspath(HERE.parent))
import _paths  # noqa: F401,E402

import project_resources  # noqa: E402
import project_resources_api  # noqa: E402
import resource_contract  # noqa: E402
import workitem_resources  # noqa: E402
import workitem_resources_api  # noqa: E402
import object_scope  # noqa: E402
import oc_app_bridge  # noqa: E402
from oc_app.domains.project.infrastructure import ProjectDocumentNotFound, ProjectDocuments  # noqa: E402
from oc_app.domains.workitem.infrastructure import ArtifactNotFound, ArtifactResources, WorkUnitNotFound, WorkUnitResources  # noqa: E402


checks = []


def check(label, condition, detail=""):
    checks.append(bool(condition))
    print(("✅" if condition else "❌") + " " + label
          + ((" — " + str(detail)) if detail else ""))


def denied(call):
    try:
        call()
    except resource_contract.ResourceNotFound:
        return True
    return False


class Rows:
    def __init__(self, values):
        self.values = values

    def get_by_id(self, value):
        row = self.values.get(value)
        if row is None:
            raise KeyError(value)
        return dict(row)


class FakeMCP:
    def __init__(self):
        self.resources = {}

    def resource(self, uri):
        def decorate(function):
            self.resources[uri] = function
            return function
        return decorate


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def project_checks(root):
    project = root / "project"
    project.mkdir()
    (project / "README.md").write_text("alpha 🌱 beta", encoding="utf-8")
    surface = project_resources.ProjectDocumentResources(
        repo_root=root,
        project_reader=lambda slug: {"local_workdir": os.fspath(project)}
        if slug == "demo" else None,
    )
    payload = surface.read("repo://demo/README.md")
    check("repo owner reads a Project document",
          payload["contents"][0]["text"] == "alpha 🌱 beta")
    check("repo Resource preserves a UTF-8 byte budget",
          surface.read_text("demo", "README.md", byte_budget=8) == "alpha ")
    check("repo owner rejects traversal",
          denied(lambda: surface.read("repo://demo/../secret")))
    check("repo owner makes unknown Project indistinguishable from absence",
          denied(lambda: surface.read("repo://unknown/README.md")))

    migrated = ProjectDocuments(lambda slug: project if slug == "demo" else (_ for _ in ()).throw(KeyError(slug)))
    check("oc_app repo adapter reads the same Project document",
          migrated.read_text("demo", "README.md") == payload["contents"][0]["text"])
    check("oc_app repo adapter preserves a UTF-8 byte budget",
          migrated.read_text("demo", "README.md", byte_budget=8) == "alpha ")
    try:
        migrated.read_text("demo", "../secret")
    except ProjectDocumentNotFound:
        escaped = True
    else:
        escaped = False
    check("oc_app repo adapter rejects traversal", escaped)

    old_visible, old_documents = object_scope.visible_projects, oc_app_bridge.project_documents
    try:
        object_scope.visible_projects = lambda principal: ["demo"]
        oc_app_bridge.project_documents = lambda *, project_root: ProjectDocuments(lambda slug: project)
        mcp = FakeMCP()
        project_resources_api.register(mcp, io=direct_io, principal="founder", role="cockpit",
                                       cockpit_principals={"founder"})
        got = asyncio.run(mcp.resources["repo://{project}/{path}"]("demo", "README.md"))
        check("Project MCP repo handler calls the oc_app adapter", got == "alpha 🌱 beta")
    finally:
        object_scope.visible_projects, oc_app_bridge.project_documents = old_visible, old_documents

    old_visible = object_scope.visible_projects
    old_context, old_session = oc_app_bridge.project_context, oc_app_bridge.project_session
    try:
        object_scope.visible_projects = lambda principal: ["demo"]
        oc_app_bridge.project_context = lambda slug: {"kind": "context", "project": slug}
        oc_app_bridge.project_session = lambda slug, *, project_record: {
            "kind": "session", "project": slug, "subject": project_record({"slug": slug})}
        mcp = FakeMCP()
        project_resources_api.register(mcp, io=direct_io, principal="founder", role="cockpit",
                                       cockpit_principals={"founder"})
        context = asyncio.run(mcp.resources["project://{project}/context"]("demo"))
        session = asyncio.run(mcp.resources["project://{project}/session"]("demo"))
        check("Project MCP Context/Session handlers call the oc_app bridge",
              '"kind": "context"' in context and '"kind": "session"' in session)
    finally:
        object_scope.visible_projects = old_visible
        oc_app_bridge.project_context, oc_app_bridge.project_session = old_context, old_session


def workitem_checks(root):
    unit = root / "work"
    (unit / "context").mkdir(parents=True)
    (unit / "context/spec.md").write_text("# Spec\nbody", encoding="utf-8")
    migrated_work = WorkUnitResources(authorize=lambda project: None,
                                      resolve=lambda uri: unit if uri == "work://demo/unit" else unit / "context/spec.md"
                                      if uri == "work://demo/unit/context/spec.md" else None)
    check("oc_app Work Unit adapter reads a file", migrated_work.read("demo", "unit/context/spec.md") == "# Spec\nbody")
    check("oc_app Work Unit adapter lists a directory", migrated_work.read("demo", "unit") == "context/spec.md")
    try:
        migrated_work.read("demo", "../secret")
    except WorkUnitNotFound:
        escaped = True
    else:
        escaped = False
    check("oc_app Work Unit adapter rejects traversal", escaped)
    index = unit / "artifact-index.yaml"
    artifact = {
        "schema_version": 1,
        "workitem_ref": "workitem://demo/wi_owner-resource",
        "artifacts": [{
            "artifact_id": "release",
            "title": "Release",
            "producer_card_ref": "kanban://demo/wi_owner-resource-closeout/card-1",
            "producer_role_ref": "agent://architect",
            "refs": ["repo://demo/README.md", "work://demo/unit/context/spec.md"],
            "summary": "Accepted deliverable",
            "verified_by_refs": ["work://demo/unit/context/acceptance.md"],
        }],
    }
    index.write_text(yaml.safe_dump(artifact, sort_keys=False), encoding="utf-8")
    rows = Rows({
        "wi_owner-resource": {
            "id": "wi_owner-resource",
            "project_ref": "project://demo",
            "status": "accepted",
            "artifact_index_ref": "work://demo/unit/artifact-index.yaml",
        },
        "wi_active-resource": {
            "id": "wi_active-resource",
            "project_ref": "project://demo",
            "status": "active",
            "artifact_index_ref": "work://demo/unit/artifact-index.yaml",
        },
    })
    grants = []

    def authorize(project):
        grants.append(project)
        if project != "demo":
            raise PermissionError(project)

    def resolve(uri):
        paths = {
            "work://demo/unit": unit,
            "work://demo/unit/context/spec.md": unit / "context/spec.md",
            "work://demo/unit/artifact-index.yaml": index,
        }
        return paths.get(uri)

    surface = workitem_resources.WorkItemBodyResources(
        workitems=rows, authorize=authorize, resolve=resolve)
    check("work owner reads a Work Unit file",
          surface.work_unit("demo", "unit/context/spec.md") == "# Spec\nbody")
    listing = surface.work_unit("demo", "unit")
    check("work owner lists a Work Unit without aggregating bodies",
          listing.splitlines() == ["artifact-index.yaml", "context/spec.md"], listing)
    check("work owner invokes Project authorization", grants == ["demo", "demo"], grants)
    check("work owner rejects traversal",
          denied(lambda: surface.work_unit("demo", "unit/../secret")))
    accepted = surface.artifact("wi_owner-resource", "release")
    check("artifact owner returns accepted metadata and explicit refs only",
          accepted["artifact_id"] == "release"
          and accepted["refs"] == artifact["artifacts"][0]["refs"]
          and "body" not in accepted, accepted)
    migrated_artifact = ArtifactResources(find_workitem=rows.get_by_id, authorize=authorize,
                                          resolve=resolve, valid_index=lambda document: document == artifact)
    check("oc_app Artifact adapter preserves accepted metadata", migrated_artifact.read("wi_owner-resource", "release") == accepted)
    try:
        migrated_artifact.read("wi_active-resource", "release")
    except ArtifactNotFound:
        hidden_active = True
    else:
        hidden_active = False
    check("oc_app Artifact adapter hides unaccepted WorkItems", hidden_active)
    check("artifact owner hides unaccepted WorkItems",
          denied(lambda: surface.artifact("wi_active-resource", "release")))
    check("artifact owner hides unknown artifacts",
          denied(lambda: surface.artifact("wi_owner-resource", "missing")))
    check("artifact owner rejects malformed ids",
          denied(lambda: surface.artifact("../owner", "release")))


def registration_checks():
    project_templates = {item["uriTemplate"] for item in project_resources.templates()}
    workitem_templates = {item["uriTemplate"] for item in workitem_resources.templates()}
    check("Project owner declares repo Resource",
          "repo://{project}/{path}" in project_templates, sorted(project_templates))
    check("WorkItem owner declares work and artifact Resources",
          {"work://{project}/{path}", "artifact://{workitem}/{artifact}"}
          <= workitem_templates, sorted(workitem_templates))
    project_mcp, workitem_mcp = FakeMCP(), FakeMCP()
    project_resources_api.register(project_mcp, io=direct_io, principal="founder",
                                   role="cockpit", cockpit_principals={"founder"})
    workitem_resources_api.register(workitem_mcp, io=direct_io, principal="founder",
                                    role="cockpit", cockpit_principals={"founder"})
    check("MCP registration exposes owner templates directly",
          "repo://{project}/{path}" in project_mcp.resources
          and "work://{project}/{path}" in workitem_mcp.resources
          and "artifact://{workitem}/{artifact}" in workitem_mcp.resources)


def main():
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        project_checks(root)
        workitem_checks(root)
    registration_checks()
    passed = sum(checks)
    print("\nowner body resources: %d/%d passed" % (passed, len(checks)))
    raise SystemExit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
