"""WorkItem Controller contract with explicit Host runtime ports."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.project import ProjectRole
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.capabilities.workitem import WorkItemRole
from oc_app.modules.workitem.adapters import ObjectDbWorkItemRepository
from oc_app.modules.workitem.domain import WorkItem
from oc_app.tests.check_workitem_model import payload


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-workitem-domain-") as directory:
        path = Path(directory) / "oc.db"
        ObjectDbProjectRepository(path).put(Project.model_validate({"slug": "one-creator", "title": "One Creator", "category": "product", "area": "product",
            "description": "A product for creating and operating projects.", "owner_ref": "principal://founder", "revision": 1,
            "created_at": "t", "updated_at": "t"}), expected_revision=None)
        item = WorkItem.model_validate(payload())
        ObjectDbWorkItemRepository(path).put(item, expected_revision=None)
        ports = {
            "bind_root": lambda manifest, persist: persist(
                manifest, binding_state="bound", root_card_ref=manifest["runtime"]["board_ref"] + "/root",
                last_error=None),
            "card_done": lambda _item: True,
            "orphan_gate": lambda: [],
            "artifact_index": lambda ref, _path: {"workitem_ref": ref},
            "receipt": lambda _item, outcome, _actor, evidence: {"outcome": outcome, "evidence": evidence},
            "harvest": lambda _item: {"harvested": True},
            "cancel_subgraph": lambda _item: {"archived": ["root"], "failed": []},
        }
        api = SystemAPI(compile_parts(name="workitem-domain", roots=(ProjectRole, WorkItemRole),
            channels=OneCreatorChannels(goal_db_path=path, storage_root=directory,
                                        principal="founder", founder=True,
                                        workitem_clock=lambda: "2026-08-22T00:00:00Z",
                                        workitem_runtime_ports=ports)).disclosure)
        assert (await api.invoke_read_only("workitem/list-workitems", {"project": "one-creator"}))["count"] == 1
        assert (await api.invoke_read_only("workitem/get-workitem", {"workitem_ref": item.ref}))["ref"] == item.ref
        labels = {"kind": "feature", "intent": "build", "source": "founder", "impact": "low",
                  "urgency": "normal", "risk": "low", "horizon": "this-cycle", "tags": []}
        created = await api.invoke("workitem/create-workitem", {
            "project_ref": "project://one-creator", "title": "Controller WorkItem",
            "objective": "Exercise the complete controller command chain.", "labels": labels,
            "request_id": "controller", "success_criteria": ["The command chain is verified."]})
        assert created["workitem"]["runtime"]["binding_state"] == "bound"
        ref = created["ref"]
        handoff = await api.invoke("workitem/context/write", {
            "subject_ref": ref, "ref": "context/handoff.md", "body": "Resume here.\n"})
        assert (await api.invoke_read_only("workitem/context/read", {
            "subject_ref": ref, "ref": handoff["ref"]}))["content"] == "Resume here.\n"
        updated = await api.invoke("workitem/update-workitem", {
            "workitem_ref": ref, "expected_revision": 2, "title": "Updated Controller WorkItem"})
        appended = await api.invoke("workitem/append-workitem-ledger", {
            "workitem_ref": ref, "expected_revision": updated["revision"],
            "entries": [{"ref": "success:0", "verdict": "broken", "one_line": "Not proven.",
                         "evidence_ref": "work://one-creator/evidence"}]})
        acknowledged = await api.invoke("workitem/acknowledge-workitem-ledger", {
            "workitem_ref": ref, "expected_revision": appended["revision"], "indexes": [0]})
        planned = await api.invoke("workitem/record-workitem-planner", {
            "workitem_ref": ref, "planner_ref": "agent://planner"})
        accepted = await api.invoke("workitem/accept-workitem", {
            "workitem_ref": ref, "expected_revision": planned["revision"],
            "artifact_index_ref": created["workitem"]["work_unit_ref"] + "/artifact-index.yaml"})
        assert accepted["state"] == "accepted" and acknowledged["revision"] == 5
        assert (await api.invoke_read_only("workitem/context/read", {
            "subject_ref": ref, "ref": handoff["ref"]}))["content"] == "Resume here.\n"
        try:
            await api.invoke("workitem/context/write", {
                "subject_ref": ref, "ref": "context/handoff.md", "body": "terminal write"})
        except Exception as error:
            assert "read-only" in str(error)
        else:
            raise AssertionError("terminal WorkItem context accepted a write")
        canceled = await api.invoke("workitem/create-workitem", {
            "project_ref": "project://one-creator", "title": "Cancel Controller WorkItem",
            "objective": "Exercise terminal cancel.", "labels": labels, "request_id": "controller-cancel"})
        canceled = await api.invoke("workitem/cancel-workitem", {
            "workitem_ref": canceled["ref"], "expected_revision": canceled["workitem"]["revision"]})
        assert canceled["state"] == "canceled"


def check_visibility() -> None:
    """Both Capability and HTTP inherit this Module API authorization policy."""
    with tempfile.TemporaryDirectory(prefix="oc-app-workitem-visibility-") as directory:
        path = Path(directory) / "oc.db"
        ObjectDbProjectRepository(path).put(Project.model_validate({
            "slug": "one-creator",
            "title": "One Creator",
            "category": "product",
            "area": "product",
            "description": "Visibility fixture.",
            "owner_ref": "principal://founder",
            "revision": 1,
            "created_at": "t",
            "updated_at": "t",
        }), expected_revision=None)
        repository = ObjectDbWorkItemRepository(path)
        for identifier, owner in (
            ("wi_member", "principal://member"),
            ("wi_other", "principal://other"),
            ("wi_founder", "principal://founder"),
        ):
            value = payload() | {
                "ref": f"workitem://one-creator/{identifier}",
                "id": identifier,
                "created_by_ref": owner,
                "work_unit_ref": f"work://one-creator/{identifier}-member",
                "runtime": {
                    **payload()["runtime"].model_dump(mode="json"),
                    "board_ref": f"kanban://one-creator/{identifier}-member",
                },
            }
            repository.put(WorkItem.model_validate(value), expected_revision=None)

        member = OneCreatorChannels(
            goal_db_path=path,
            storage_root=directory,
            principal="member",
            allowed_projects=("one-creator",),
        )
        visible = member.workitem_api.list_workitems()["workitems"]
        assert {row["id"] for row in visible} == {"wi_member", "wi_other", "wi_founder"}
        assert member.workitem_api.get_workitem("workitem://one-creator/wi_other")["id"] == "wi_other"
        try:
            member.workitem_api.update_workitem(
                workitem_ref="workitem://one-creator/wi_other", expected_revision=1,
                now=lambda: "t", title="must not change")
        except PermissionError as error:
            assert "read-only" in str(error)
        else:
            raise AssertionError("member changed another owner's WorkItem")
        changed = member.workitem_api.update_workitem(
            workitem_ref="workitem://one-creator/wi_member", expected_revision=1,
            title="member may change own work")
        assert changed["revision"] == 2

        founder = OneCreatorChannels(
            goal_db_path=path,
            storage_root=directory,
            principal="founder",
            founder=True,
        )
        assert founder.workitem_api.list_workitems()["count"] == 3


def main() -> int:
    asyncio.run(check())
    check_visibility()
    print("oc_app WorkItem: Contexture read, aggregate, and Host-port controller chain passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
