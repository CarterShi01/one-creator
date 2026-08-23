"""Application use case for writing a WorkItem's executable Card DAG.

Planning crosses two aggregate boundaries: WorkItem supplies the stable
RuntimeBinding and planner provenance; WorkExecution owns the Card/DAG
mutation.  Keeping that sequence here prevents private cross-domain imports.
"""
from __future__ import annotations

from oc_app.domains.work_execution.infrastructure import backlog, cards, graph
from oc_app.domains.workitem.use_cases.commands import record_planner


def commit_plan(channels, *, workitem_ref: str, subtasks: list[dict],
                planner_ref: str | None = None, workflow_ref: str | None = None) -> dict:
    item = channels.workitem_repository.item(workitem_ref)
    if item.status != "active":
        raise ValueError("only an active WorkItem can receive a plan")
    board = str(item.runtime.board_ref or "").removeprefix("kanban://")
    root = str(item.runtime.root_card_ref or "").rsplit("/", 1)[-1]
    if not board or not root or item.runtime.binding_state != "bound":
        raise ValueError("WorkItem has no bound execution root")
    rows = list(subtasks or ())
    if not rows:
        raise ValueError("subtasks must not be empty")
    # The roster is read as class metadata, not through the disclosure tree:
    # plan-time validation only needs the set of declared names.
    from oc_app.domains.team.profiles import placements
    legal_roles = set(placements())
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"subtasks[{index}] must be an object")
        assignee = str(row.get("assignee") or "").strip()
        if assignee and assignee not in legal_roles:
            raise ValueError(f"subtasks[{index}].assignee is not a declared Team Role: {assignee}")
    _project, unit = board.split("/", 1)
    backlog.register_memory_space(unit_dir=channels.work_execution_unit_path)
    # Planner provenance may intentionally be absent (for example a human
    # submitted an interactive plan), so it cannot decide first-vs-append.
    # The bound root's persisted Triage state is the execution truth.
    root_state = str((cards.get(root, board=board) or {}).get("status") or "")
    mode = "decompose" if root_state == "triage" else "append"
    workflow = str(workflow_ref or "").removeprefix("workflow://").strip() or None
    if workflow is not None and not item.execution_policy.workflow_ref:
        raise ValueError("workflow_ref requires a Workflow-bound WorkItem")
    result = graph.write_graph(
        root, rows, board=board,
        root_assignee=str(item.execution_policy.coordinator_role_ref or "agent://cto").removeprefix("agent://"),
        mode=mode, workflow=workflow,
    )
    if not result.get("ok"):
        return result
    planner = record_planner(channels.workitem_repository, workitem_ref=workitem_ref,
                             planner_ref=planner_ref, now=channels.workitem_clock)
    return {**result, "workitem_ref": workitem_ref, "planner": planner,
            "workflow_ref": f"workflow://{workflow}" if workflow else None}


__all__ = ["commit_plan"]
