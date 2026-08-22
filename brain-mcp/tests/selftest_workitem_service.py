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
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))   # repo root
from domain import InvariantError  # noqa: E402
from workitem_errors import WorkItemValidationError  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from workitem_service import (  # noqa: E402
    WorkItemService,
    _declared_role_refs,
    _internal_workflow_refs,
)
from workitem_store import WorkItemStore  # noqa: E402


REQUEST_ID = "7195853d-f6f1-4b98-a17a-5ca750e40b5d"


def authority():
    return {
        "project_refs": {"project://one-creator"},
        "goal_refs": {"goal://ship"},
        "role_refs": {"agent://cto", "agent://dev", "agent://qa"},
        "hand_refs": {"hand://cc-core", "hand://hermes-core"},
        "workflow_refs": {"workflow://cross-validate"},
    }


def draft():
    return {
        "title": "Ship Context Reader",
        "objective": "Provide scoped Context reads",
        "project_ref": "project://one-creator",
        "goal_refs": ["goal://ship"],
        "success_criteria": ["reader passes"],
        "constraints": ["Backlog remains Card authority"],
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


class FakeKanban:
    """Host-only root-card port for the aggregate test.

    The domain test needs the root saga to complete, but does not test the
    Backlog transport (that belongs to selftest_workitem_backlog_integration).
    """
    def find_by_created_by(self, *_args, **_kwargs):
        return {"cards": []}

    def ensure_board(self, _board):
        return {"ok": True}

    def create(self, *_args, **_kwargs):
        return {"id": "TASK-1"}


def main():
    root = tempfile.mkdtemp(prefix="oc-workitem-service-")
    try:
        assert "agent://team-builder" in _declared_role_refs(
            {"roles": [{"name": "dev"}]})
        workflow_refs = _internal_workflow_refs()
        assert "workflow://oc-reflux-reflect-weekly" in workflow_refs
        assert "workflow://notebook-gardener-weekly" not in workflow_refs
        service = WorkItemService(
            WorkItemStore(root=root), authority_provider=authority,
            clock=lambda: "2026-07-30T00:00:00Z", kanban=FakeKanban())
        # The same OC App root saga as production, with only the host runtime
        # seam supplied by this isolated test.
        import wiring
        wiring.wire_workitem_citizen(service=service)
        create = lambda document, request_id=None: service.create_with_root(
            document, created_by_ref="principal://founder", request_id=request_id)
        first = create(draft(), request_id=REQUEST_ID)
        assert first["deduped"] is False
        item = first["workitem"]
        ref = "workitem://one-creator/%s" % item["id"]
        from oc_app.domains.workitem.models import board_ref_for_work_unit, work_unit_ref
        unit_ref = work_unit_ref(item["context"])
        board_ref = board_ref_for_work_unit(unit_ref)
        # One WorkItem, one board; the board and the Storage Work Unit share the same project/unit.
        assert item["runtime"] == {
            "board_ref": board_ref, "root_card_ref": board_ref + "/TASK-1",
            "binding_state": "bound", "last_error": None}
        # A newly created item lands only under `work://` (the central Storage Memory space).
        assert unit_ref.startswith("work://one-creator/%s-" % item["id"]), unit_ref
        assert set(item["context"]) == {
            "version", "environment", "sources", "sinks", "channels"}, item["context"]
        required_units = [source for source in item["context"]["sources"]
                          if source["kind"] == "work-unit" and source.get("required")]
        assert len(required_units) == 1 and required_units[0]["ref"] == unit_ref
        import context_compiler
        card = {"id": "TASK-1", "context": "Card worker projection",
            "tool_policy": {"filesystem": "read-only"}}
        envelope = context_compiler.compile_workitem_session(
            card, board_ref, principal="founder", budget=3, store=service.store)
        assert envelope["subject"]["workitem_ref"] == ref
        assert envelope["subject"]["card"] == card
        assert envelope["context"]["subject_ref"] == ref
        assert envelope["runtime_policy"]["tool_policy"] == card["tool_policy"]
        required = [source for source in envelope["context"]["inventory"]["sources"]
                if source.get("required")]
        assert {source["id"] for source in required} == {"workitem", "work-unit"}
        again = create(draft(), request_id=REQUEST_ID)
        assert again["deduped"] is True and again["workitem"]["id"] == item["id"]
        changed = draft(); changed["title"] = "Different request body"
        try:
            create(changed, request_id=REQUEST_ID)
            raise AssertionError("same request id with different draft must conflict")
        # The OC App bridge reports the idempotency collision as a typed
        # validation error; it remains distinct from a replay.
        except WorkItemValidationError:
            pass

        invalid = draft()
        invalid["execution_policy"] = copy.deepcopy(invalid["execution_policy"])
        invalid["execution_policy"]["allowed_hand_refs"] = ["hand://missing"]
        try:
            create(invalid)
            raise AssertionError("unknown Hand must fail")
        except (InvariantError, ValidationError):
            pass

        # A two-segment shape that's syntactically valid but doesn't match the Context unit must still be rejected.
        rogue = copy.deepcopy(service.store.get(ref))
        rogue["runtime"]["board_ref"] = "kanban://one-creator/%s-different" % item["id"]
        assert service.contract.validation_errors(rogue, **authority()), \
            "board_ref 与 Context unit 不一致必须被拒绝"

        print("PASS WorkItemService compile/authority/idempotency/context-board identity")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
