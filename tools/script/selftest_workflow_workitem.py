#!/usr/bin/env python3
"""Vendor-free contract tests for Workflow -> WorkItem -> Backlog root graphs."""

import asyncio
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import workflow as W  # noqa: E402
import idea_top3_to_workitem as IDEA  # noqa: E402
import workflow_trigger as TRIGGER  # noqa: E402
from workitem_errors import WorkItemConflict  # noqa: E402
from oc_app.domains.workitem.models import default_workitem_context  # noqa: E402


class FakeWorkItems:
    def __init__(self):
        self.calls = []
        self.request_id = None

    def create_with_root(self, draft, created_by_ref, request_id):
        deduped = self.request_id == request_id
        self.request_id = request_id
        self.calls.append((draft, created_by_ref, request_id))
        slug = draft["project_ref"][len("project://"):]
        return {
            "deduped": deduped,
            "workitem": {
                "id": "wi_workflow",
                "project_ref": draft["project_ref"],
                "created_by_ref": created_by_ref,
                "success_criteria": list(draft["success_criteria"]),
                "constraints": list(draft["constraints"]),
                "context": default_workitem_context(
                    "work://%s/wi_workflow-test" % slug),
                "execution_policy": dict(draft["execution_policy"]),
                "runtime": {
                    "board_ref": "kanban://%s/wi_workflow-test" % slug,
                    "root_card_ref": "kanban://%s/wi_workflow-test/t_root" % slug,
                },
            },
        }


class DriftWorkItems:
    def __init__(self):
        self.lookups = []

    def create_with_root(self, draft, created_by_ref, request_id):
        raise WorkItemConflict("same request identity, changed template payload")

    def get_by_create_request(self, project_ref, created_by_ref, request_id):
        self.lookups.append((project_ref, created_by_ref, request_id))
        slug = project_ref[len("project://"):]
        return {
            "id": "wi_old_run", "project_ref": project_ref,
            "created_by_ref": created_by_ref,
            "success_criteria": ["old criterion"], "constraints": ["old constraint"],
            "context": default_workitem_context(
                "work://%s/wi_old_run-flow" % slug),
            "execution_policy": {
                "coordinator_role_ref": "agent://cto",
                "workflow_ref": "workflow://contract-flow",
            },
            "runtime": {
                "board_ref": "kanban://%s/wi_old_run-flow" % slug,
                "root_card_ref": "kanban://%s/wi_old_run-flow/t_root" % slug,
            },
        }


class FakeGraphWriter:
    def __init__(self):
        self.calls = []

    def __call__(self, root_id, children, workflow_template_id, root_assignee, board=None):
        deduped = bool(self.calls)
        self.calls.append({
            "root_id": root_id,
            "children": children,
            "workflow_template_id": workflow_template_id,
            "root_assignee": root_assignee,
            "board": board,
        })
        return {
            "ok": True,
            "deduped": deduped,
            "root_id": root_id,
            "tasks": {child["step_key"]: "t_%s" % child["step_key"] for child in children},
        }


def main():
    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name)

    wf = {
        "name": "contract-flow",
        "version": 2,
        "description": "Ship one tested result",
        "project_ref": "project://one-creator",
        "automation": {"mode": "mode-a",
                       "preferred_hand_refs": ["hand://cc-core"],
                       "allowed_hand_refs": ["hand://cc-core", "hand://hermes-core"]},
        "inputs": {"target": "default"},
        "tasks": [
            {"id": "build", "role": "dev", "skills": ["software-development"],
             "prompt": "Build {{target}}"},
            {"id": "verify", "role": "qa", "parents": ["build"], "gate": "human",
             "prompt": "Verify {{target}}"},
        ],
    }
    errors, _warnings = W.validate_workflow(
        dict(wf, project_ref="project://missing"),
        {"cto", "dev", "qa"}, {"software-development"},
        project_refs={"project://one-creator"})
    check("unknown Project ref fails before runtime",
          any("Project 声明层" in error for error in errors))
    try:
        W.instantiate(wf, overrides={"typo": "ignored"}, dry=True)
        unknown_input_rejected = False
    except ValueError:
        unknown_input_rejected = True
    check("unknown input override fails closed", unknown_input_rejected)
    workitems = FakeWorkItems()
    graphs = FakeGraphWriter()
    wakes = []
    first = W.instantiate(
        wf, board="one-creator/wi_workflow-test", overrides={"target": "release"}, run_id="stable-run",
        workitems=workitems, graph_writer=graphs,
        wake=lambda manifest: wakes.append(manifest["id"]),
    )
    second = W.instantiate(
        wf, board="one-creator/wi_workflow-test", overrides={"target": "release"}, run_id="stable-run",
        workitems=workitems, graph_writer=graphs,
        wake=lambda manifest: wakes.append(manifest["id"]),
    )

    draft, actor, request_id = workitems.calls[0]
    children = graphs.calls[0]["children"]
    check("one WorkItem draft owns project and workflow ref",
          draft["project_ref"] == "project://one-creator"
          and draft["execution_policy"]["workflow_ref"] == "workflow://contract-flow"
          and draft["autonomy"] == "mode-a"
          and draft["execution_policy"]["preferred_hand_refs"] == ["hand://cc-core"]
          and draft["execution_policy"]["allowed_hand_refs"]
              == ["hand://cc-core", "hand://hermes-core"])
    check("workflow actor and arbitrary run id compile to stable UUID",
          actor == "principal://founder" and request_id == workitems.calls[1][2]
          and W._request_uuid("contract-flow", "stable-run") == request_id)
    check("durable graph completion emits only a best-effort Runner wake hint",
          wakes == ["wi_workflow", "wi_workflow"])
    check("input identity is metadata-only digest",
          any(value.startswith("Workflow input digest: sha256:") for value in draft["constraints"])
          and "release" not in " ".join(draft["constraints"]))
    check("every Card brief carries WorkItem intent and Context refs",
          all("WorkItem: workitem://one-creator/wi_workflow" in child["body"]
              and "Relevant success criteria:" in child["body"]
              and "work://one-creator/wi_workflow-test" in child["body"]
              for child in children))
    check("template parents map to native child indices",
          children[0]["parents"] == [] and children[1]["parents"] == [0])
    check("skills and human gate survive compilation",
          children[0]["skills"] == ["software-development"]
          and children[1]["gate"] == "human")
    check("root graph replaces completed audit anchor",
          first["root"] == "t_root" and "anchor" not in first and len(first["tasks"]) == 2)
    check("same run id retries same WorkItem/root graph",
          second["deduped"] is True and second["root"] == first["root"]
          and second["tasks"] == first["tasks"])

    drift_workitems = DriftWorkItems()
    drift_graph_writes = FakeGraphWriter()
    drift = W.instantiate(
        wf, run_id="stable-run", workitems=drift_workitems,
        graph_writer=drift_graph_writes,
        graph_reader=lambda root, workflow, board=None: {
            "ok": True, "complete": True, "deduped": True,
            "root_id": root, "tasks": {"old-step": "TASK-OLD"},
        },
        wake=lambda _manifest: None,
    )
    check("stable run adopts its old durable graph across template drift",
          drift["deduped"] and drift["template_drift"]
          and drift["tasks"] == {"old-step": "TASK-OLD"}
          and drift_graph_writes.calls == [] and len(drift_workitems.lookups) == 1)

    try:
        W.instantiate(
            wf, board="other", run_id="other", workitems=FakeWorkItems(),
            graph_writer=FakeGraphWriter(), wake=lambda _manifest: None,
        )
        mismatch_rejected = False
    except ValueError:
        mismatch_rejected = True
    check("board cannot diverge from exact WorkItem unit board", mismatch_rejected)

    idea_workitems = FakeWorkItems()
    idea_payload = '{"date":"2026-07-31","top3":[]}'
    idea = IDEA.create(idea_payload, workitems=idea_workitems)
    idea_draft = idea_workitems.calls[0][0]
    check("idea-top3 uses payload-keyed cto WorkItem root on idea-factory",
          IDEA.run_id_for(idea_payload).startswith("idea-top3:2026-07-31:")
          and idea["workitem"]["project_ref"] == "project://idea-factory"
          and idea_draft["execution_policy"]["coordinator_role_ref"] == "agent://cto"
          and idea_draft["execution_policy"]["workflow_ref"] is None)
    large_workitems = FakeWorkItems()
    IDEA.create("x" * 9000, workitems=large_workitems)
    check("idea-top3 bounds WorkItem objective",
          len(large_workitems.calls[0][0]["objective"]) <= 8000
          and "[truncated by trigger adapter]" in large_workitems.calls[0][0]["objective"])

    remote_calls = []

    async def fake_brain(tool, arguments, url=None):
        remote_calls.append((tool, arguments, url))
        if tool == "workitem_create":
            return {"ok": True, "deduped": False, "workitem": {
                "id": "wi_remote", "project_ref": "project://idea-factory",
                "runtime": {"root_card_ref": "kanban://idea-factory/unit/TASK-1"},
            }}
        return {"ok": True, "project": arguments["project"], "seq": 1}

    original_call = TRIGGER.call_brain
    TRIGGER.call_brain = fake_brain
    try:
        remote = asyncio.run(IDEA.create_remote(idea_payload, "http://brain"))
    finally:
        TRIGGER.call_brain = original_call
    check("idea-top3 Hermes trigger delegates WorkItem authority and kick to Brain",
          [call[0] for call in remote_calls] == ["workitem_create", "work_runner_kick"]
          and remote["workitem"]["id"] == "wi_remote" and remote["root"] == "TASK-1"
          and remote_calls[0][1]["request_id"] == idea["request_id"])

    source = open(os.path.join(HERE, "workflow.py"), encoding="utf-8").read()
    check("workflow no longer creates a completed anchor",
          "__anchor__" not in source and "complete_task(" not in source)

    passed = sum(checks)
    print("workflow WorkItem selftest: %d passed, %d failed" % (passed, len(checks) - passed))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
