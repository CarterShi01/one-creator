"""Project Intent read controller contract check."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import SystemAPI
from contexture.core.model.system_api import Refused
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.project import ProjectRole
from oc_app.capabilities.project_intent import ProjectIntentRole
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.modules.project_intent.adapters import ObjectDbProjectIntentRepository
from oc_app.modules.project_intent.domain import IntentNode, make_ref


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-intent-domain-") as directory:
        path = Path(directory) / "oc.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        ObjectDbProjectRepository(path).put(Project.model_validate({"slug": "one-creator", "title": "One Creator", "category": "product", "area": "product",
            "description": "A product for creating and operating projects.", "owner_ref": "principal://founder", "revision": 1,
            "created_at": "t", "updated_at": "t"}), expected_revision=None)
        ref = make_ref("one-creator", "I-ABCDEF123456")
        ObjectDbProjectIntentRepository(path).put(IntentNode(ref=ref, node_id="I-ABCDEF123456", project_ref="project://one-creator",
            kind="intent", title="Ship", refinement_mode="all", created_by_ref="principal://founder", created_at="t", updated_at="t", revision=1), expected_revision=None)
        api = SystemAPI(compile_parts(name="intent-domain", roots=(ProjectRole, ProjectIntentRole),
            channels=OneCreatorChannels(goal_db_path=path, principal="founder",
                                        project_intent_clock=lambda: "2026-08-22T00:00:00Z")).disclosure)
        assert (await api.invoke_read_only("project-intent/get-intent-node", {"node_ref": ref}))["ref"] == ref
        graph = await api.invoke_read_only("project-intent/read-intent-graph", {"project": "one-creator"})
        assert len(graph["nodes"]) == 1 and not graph["errors"]
        assert (await api.invoke_read_only("project-intent/validate-intent-graph", {"project": "one-creator"}))["ok"]
        assert (await api.invoke_read_only("project-intent/ask-intent-context", {"project": "one-creator"}))["protocol"] == "oc.project-intent/v1"
        created = await api.invoke("project-intent/create-intent-node", {
            "project_ref": "project://one-creator", "kind": "intent", "title": "Verify controller writes",
            "request_id": "controller-write"})
        assert created["created"] and created["entry"]["created_by_ref"] == "principal://founder"
        patched = await api.invoke("project-intent/patch-intent-node", {
            "node_ref": created["ref"], "expected_revision": 1, "body": "The controller reaches the use case."})
        assert patched["revision"] == 2
        linked = await api.invoke("project-intent/replace-intent-links", {
            "node_ref": created["ref"], "expected_revision": 2, "refined_by": [ref]})
        assert linked["revision"] == 3
        accepted = await api.invoke("project-intent/accept-intent-node", {
            "node_ref": created["ref"], "expected_revision": 3})
        assert accepted["state"] == "accepted"
        try:
            await api.invoke_read_only("project-intent/create-intent-node", {
                "project_ref": "project://one-creator", "kind": "intent", "title": "must not write"})
        except Refused:
            pass
        else:
            raise AssertionError("Project Intent controller write leaked through read-only API")


def main() -> int:
    asyncio.run(check())
    print("oc_app Project Intent: Contexture read and mutation controller contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
