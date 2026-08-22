#!/usr/bin/env python3
"""Real WorkItem board identity through the Backlog facade, without a vendor binary.

The Backlog CLI transport is replaced at its lowest write seam; WorkItem compilation,
citizen persistence, root saga, facade board parsing, and Storage unit addressing are real.
"""

import os
import shutil
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

import backlog_backend as B  # noqa: E402
import kanban_tools as K  # noqa: E402
import wiring  # noqa: E402
from workitem_service import WorkItemService  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402


REQUEST_ID = "9f85d95c-57f1-42aa-9c18-f0b1376ba57e"


def authority():
    return {
        "project_refs": {"project://one-creator"},
        "goal_refs": set(),
        "role_refs": {"agent://cto", "agent://dev"},
        "hand_refs": {"hand://cc-core"},
        "workflow_refs": set(),
    }


def draft():
    return {
        "project_ref": "project://one-creator",
        "title": "Prove the fresh Backlog path",
        "objective": "Bind a WorkItem root through the real two-segment facade.",
        "goal_refs": [],
        "success_criteria": ["root binding is bound"],
        "constraints": [],
        "labels": {
            "kind": "integration", "intent": "validate", "source": "founder",
            "impact": "high", "urgency": "normal", "risk": "low",
            "horizon": "today", "tags": ["storage"],
        },
        "execution_policy": {
            "coordinator_role_ref": "agent://cto",
            "required_role_refs": ["agent://dev"],
            "allowed_role_refs": ["agent://cto", "agent://dev"],
            "preferred_hand_refs": ["hand://cc-core"],
            "allowed_hand_refs": ["hand://cc-core"],
            "workflow_ref": None,
        },
    }


def main():
    root = tempfile.mkdtemp(prefix="oc-wi-backlog-integration-")
    calls = []
    original_init, original_create, original_edit = B.init_unit, B.create_card, B.edit_card
    try:
        units = os.path.join(root, "units")
        B.register_memory_space(
            projects=lambda: [], units=lambda _project: [],
            unit_dir=lambda project, unit: os.path.join(units, project, unit),
        )

        # `create_with_root` provisions the unit before writing the root card.  Stub that
        # transport seam as well as create/edit: this test deliberately proves the OC
        # identity/saga wiring on a bare host, not the separately gated Backlog binary.
        B.init_unit = lambda project, unit, name=None: {
            "ok": True, "statuses": list(B.OC_STATUSES),
        }

        def create_card(project, unit, title, **kwargs):
            calls.append(("create", project, unit, title, kwargs))
            return {"ok": True, "id": "TASK-1"}

        def edit_card(project, unit, card_id, **kwargs):
            calls.append(("edit", project, unit, card_id, kwargs))
            return {"ok": True}

        B.init_unit = lambda project, unit, name=None: {"ok": True}
        B.create_card, B.edit_card = create_card, edit_card
        service = WorkItemService(
            WorkItemStore(root=os.path.join(root, "manifests")),
            authority_provider=authority,
            clock=lambda: "2026-08-12T00:00:00Z",
            kanban=K,
        )
        wiring.wire_workitem_citizen(service=service)
        result = service.create_with_root(draft(), request_id=REQUEST_ID)
        item = result["workitem"]
        from oc_app.domains.workitem.models import board_ref_for_work_unit, work_unit_ref
        unit_ref = work_unit_ref(item["context"])
        board_ref = item["runtime"]["board_ref"]
        project, unit = board_ref[len("kanban://"):].split("/", 1)

        assert board_ref == board_ref_for_work_unit(unit_ref)
        assert item["runtime"]["binding_state"] == "bound"
        assert item["runtime"]["root_card_ref"] == board_ref + "/TASK-1"
        assert calls[0][0:3] == ("create", project, unit), calls
        assert B.backlog_dir(project, unit) == os.path.join(units, project, unit, "backlog")
        try:
            K.find_by_created_by("marker", board=item["id"])
            raise AssertionError("single-segment WorkItem board must be rejected")
        except ValueError:
            pass

        print("PASS WorkItem→two-segment board→Backlog unit root binding")
        return 0
    finally:
        B.init_unit, B.create_card, B.edit_card = original_init, original_create, original_edit
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
