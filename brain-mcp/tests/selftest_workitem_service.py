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
        assert item["runtime"] == {
            "board_ref": "kanban://one-creator", "root_card_ref": None,
            "binding_state": "pending", "last_error": None}
        assert item["context"]["root_ref"].startswith(
            "repo://one-creator/docs/work/%s-" % item["id"])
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
        print("PASS WorkItemService compile/authority/idempotency/update")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())