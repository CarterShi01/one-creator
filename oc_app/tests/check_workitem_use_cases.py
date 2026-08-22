"""WorkItem pure write protocol before runtime/controller cutover."""

from __future__ import annotations

import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "brain-mcp" / "kernel") not in sys.path:
    sys.path.insert(0, str(ROOT / "brain-mcp" / "kernel"))
from oc_app.domains.project.infrastructure import ObjectDbProjectRepository
from oc_app.domains.project.models import Project
from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
from oc_app.domains.workitem.use_cases import (accept_workitem, acknowledge_ledger, append_ledger, bind_runtime,
                                                cancel_workitem, concern_table, create_workitem, record_planner,
                                                update_workitem, view_workitem)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-workitem-usecases-") as directory:
        path = Path(directory) / "oc.db"
        ObjectDbProjectRepository(path).put(Project.model_validate({"slug": "one-creator", "title": "One Creator", "category": "product",
            "area": "product", "description": "Product.", "owner_ref": "principal://founder", "revision": 1,
            "created_at": "t", "updated_at": "t"}), expected_revision=None)
        repo = ObjectDbWorkItemRepository(path)
        now = lambda: "2026-08-22T00:00:00Z"
        created = create_workitem(repo, project_ref="project://one-creator", title="Ship release", objective="Ship a release users can install.",
                                  labels={"kind": "feature", "intent": "build", "source": "founder", "impact": "medium", "urgency": "normal",
                                  "risk": "low", "horizon": "this-week", "tags": []}, created_by_ref="principal://founder", request_id="release",
                                  now=now, project_exists=lambda ref: ref == "project://one-creator", goal_exists=lambda _ref: False,
                                  autonomy="mode-a", success_criteria=["Users can install it."])
        assert created["created"]
        duplicate = create_workitem(repo, project_ref="project://one-creator", title="Ship release", objective="Ship a release users can install.",
                                    labels={"kind": "feature", "intent": "build", "source": "founder", "impact": "medium", "urgency": "normal",
                                    "risk": "low", "horizon": "this-week", "tags": []}, created_by_ref="principal://founder", request_id="release",
                                    now=now, project_exists=lambda ref: ref == "project://one-creator", goal_exists=lambda _ref: False,
                                    autonomy="mode-a", success_criteria=["Users can install it."])
        assert duplicate["deduped"]
        ref = created["ref"]
        update_workitem(repo, workitem_ref=ref, expected_revision=1, now=now, goal_exists=lambda _ref: False, title="Ship verified release")
        item = repo.item(ref)
        assert item.execution_policy.tool_policy is not None and item.execution_policy.tool_policy.filesystem == "workspace-write"
        appended = append_ledger(repo, workitem_ref=ref, expected_revision=2, now=now, entries=[{"ref": "success:0", "verdict": "broken",
                            "one_line": "Users cannot install it yet.", "evidence_ref": "work://one-creator/evidence"}])
        assert appended["appended"] == 1
        assert append_ledger(repo, workitem_ref=ref, expected_revision=3, now=now, entries=[{"ref": "success:0", "verdict": "broken",
                            "one_line": "Users cannot install it yet.", "evidence_ref": "work://one-creator/evidence"}])["deduped"]
        acknowledged = acknowledge_ledger(repo, workitem_ref=ref, indexes=[0], expected_revision=3, now=now)
        assert acknowledged["revision"] == 4
        planned = record_planner(repo, workitem_ref=ref, planner_ref="agent://planner", now=now)
        assert planned["revision"] == 5 and record_planner(repo, workitem_ref=ref, planner_ref="agent://planner", now=now)["deduped"]
        item = repo.item(ref)
        concerns = concern_table(item)
        assert concerns["concerns"] == [{"ref": "success:0", "kind": "success", "text": "Users can install it.",
                                          "verdict": "broken", "one_line": "Users cannot install it yet.",
                                          "evidence_ref": "work://one-creator/evidence", "card_ref": None}]
        assert concerns["open_broken"] == []  # acknowledged above
        # The projection is asserted directly.  It is no longer compared through
        # the retired top-level Project implementation: OC App is its authority.
        view = view_workitem(item, execution=lambda _row: {"known": False, "reason": "test"},
                             context_state=lambda _row: {"materialized": True})
        assert view["execution"]["reason"] == "test" and view["context"]["materialized"]
        bound = bind_runtime(repo, workitem_ref=ref, binding_state="bound", root_card_ref=f"{item.runtime.board_ref}/root",
                             last_error=None, expected_revision=5, now=now)
        assert bound["revision"] == 6
        item = repo.item(ref)
        accepted = accept_workitem(repo, workitem_ref=ref, expected_revision=6, now=now,
                                   artifact_index_ref=f"{item.context.sources[0].ref}/artifact-index.yaml",
                                   card_done=lambda row: row.runtime.root_card_ref is not None, orphan_gate=lambda: [],
                                   artifact_index=lambda item_ref, _index: {"workitem_ref": item_ref},
                                   receipt=lambda *_args: {"recorded": True}, harvest=lambda _row: {"harvested": True},
                                   retire_context=lambda _row: {"ok": True})
        assert accepted["state"] == "accepted" and accepted["revision"] == 7
        canceled = create_workitem(repo, project_ref="project://one-creator", title="Cancel me", objective="No longer needed.",
                                  labels={"kind": "feature", "intent": "build", "source": "founder", "impact": "medium", "urgency": "normal",
                                  "risk": "low", "horizon": "this-week", "tags": []}, created_by_ref="principal://founder", request_id="cancel",
                                  now=now, project_exists=lambda candidate: candidate == "project://one-creator", goal_exists=lambda _ref: False)
        closed = cancel_workitem(repo, workitem_ref=canceled["ref"], expected_revision=1, now=now,
                                 cancel_subgraph=lambda _row: {"archived": 1}, receipt=lambda *_args: {"recorded": True},
                                 retire_context=lambda _row: {"ok": True})
        assert closed["state"] == "canceled" and closed["revision"] == 2
    print("oc_app WorkItem: create, policy, CAS update, ledger/read projection, runtime, accept, and cancel use cases pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
