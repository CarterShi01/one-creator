#!/usr/bin/env python3
"""Offline WorkItem draft, authority, idempotency, and business-update tests."""

import copy
import os
import shutil
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
from workitem_errors import WorkItemConflict, WorkItemValidationError  # noqa: E402
from workitem_service import WorkItemService  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402


REQUEST_ID = "7195853d-f6f1-4b98-a17a-5ca750e40b5d"


def authority():
    return {
        "project_refs": {"project://one-creator"},
        "goal_refs": {"goal://ship"},
        "role_refs": {"agent://cto", "agent://dev", "agent://qa"},
        "hand_refs": {"hand://cc-core", "hand://hermes-core"},
        "workflow_refs": {"workflow://cross-validate"},
        "board_refs_by_project": {"project://one-creator": "kanban://one-creator"},
    }


def draft():
    return {
        "title": "Ship Context Reader",
        "objective": "Provide scoped Context reads",
        "project_ref": "project://one-creator",
        "goal_refs": ["goal://ship"],
        "success_criteria": ["reader passes"],
        "constraints": ["Hermes remains Task authority"],
        "labels": {
            "kind": "feature", "intent": "build", "source": "founder",
            "impact": "medium", "urgency": "normal", "risk": "low",
            "horizon": "this-cycle", "tags": ["context"],
        },
        "execution_policy": {
            "coordinator_role_ref": "agent://cto",
            "required_role_refs": ["agent://dev"],
            "allowed_role_refs": ["agent://cto", "agent://dev", "agent://qa"],
            "preferred_hand_refs": ["hand://cc-core"],
            "allowed_hand_refs": ["hand://cc-core"],
            "workflow_ref": "workflow://cross-validate",
        },
    }


def main():
    root = tempfile.mkdtemp(prefix="oc-workitem-service-")
    try:
        service = WorkItemService(
            WorkItemStore(root=root), authority_provider=authority,
            clock=lambda: "2026-07-30T00:00:00Z")
        first = service.create(draft(), request_id=REQUEST_ID)
        assert first["deduped"] is False
        item = first["workitem"]
        ref = "workitem://one-creator/%s" % item["id"]
        # 一个 WorkItem 一块板(ADR 0087 修订):板名 = WorkItem id,不再是项目板。
        assert item["runtime"] == {
            "board_ref": "kanban://%s" % item["id"], "root_card_ref": None,
            "binding_state": "pending", "last_error": None}
        # ADR 0096:新建的活落 `work://`(手侧之家);存量 `repo://` 仍合法但不再生成。
        assert item["context"]["root_ref"].startswith(
            "work://one-creator/%s-" % item["id"]), item["context"]["root_ref"]
        # 位置是状态、身份是 ref:刚建出来时"哪台机有它"还未知,必须是空 + 未推。
        assert item["context"]["locations"] == []
        assert item["context"]["shared_at"] is None
        assert item["context"]["shared_revision"] is None
        again = service.create(draft(), request_id=REQUEST_ID)
        assert again["deduped"] is True and again["workitem"]["id"] == item["id"]
        changed = draft(); changed["title"] = "Different request body"
        try:
            service.create(changed, request_id=REQUEST_ID)
            raise AssertionError("same request id with different draft must conflict")
        except WorkItemConflict:
            pass

        invalid = draft()
        invalid["execution_policy"] = copy.deepcopy(invalid["execution_policy"])
        invalid["execution_policy"]["allowed_hand_refs"] = ["hand://missing"]
        try:
            service.create(invalid)
            raise AssertionError("unknown Hand must fail")
        except WorkItemValidationError:
            pass

        updated = service.update(ref, {"title": "Updated title"}, expected_revision=1)
        assert updated["title"] == "Updated title" and updated["revision"] == 2
        try:
            service.update(ref, {"runtime": {}}, expected_revision=2)
            raise AssertionError("business update must not mutate runtime")
        except WorkItemValidationError:
            pass
        try:
            service.update(ref, {"title": "stale"}, expected_revision=1)
            raise AssertionError("stale update must conflict")
        except WorkItemConflict:
            pass
        assert service.list("project://one-creator")["items"][0]["revision"] == 2

        # ── 存量 WorkItem 必须仍可变更 ────────────────────────────────────────
        # Hermes 没有跨板搬卡的原语,所以老记录的 root card 永远在项目板上,
        # 混合模式是**永久**的。板归属判据若写成等式,这些记录会在每次
        # update/accept/cancel 上校验失败 —— 即整体冻死。这条守的就是那个。
        legacy = service.store.get(ref)
        legacy = copy.deepcopy(legacy)
        legacy["runtime"]["board_ref"] = "kanban://one-creator"
        legacy["revision"] += 1
        errors = service.contract.validation_errors(legacy, **authority())
        assert not errors, "legacy 项目板记录必须仍然合法: %s" % errors

        # 而第三种板(既不是自己的、也不是项目的)仍要被拦住
        rogue = copy.deepcopy(legacy)
        rogue["runtime"]["board_ref"] = "kanban://someone-elses-board"
        assert service.contract.validation_errors(rogue, **authority()), \
            "无关的板必须被拒绝"

        print("PASS WorkItemService compile/authority/idempotency/update/legacy-board")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())