"""The one Backlog graph writer used by WorkItem planning and Workflow templates.

Cards contain work; ``oc.db`` serializes runs; the WorkItem root is the completion
sink.  This module owns the small but critical translation between a planner's
0-based dependency graph and those persisted Backlog dependencies.
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import backlog_backend as B  # noqa: E402
import kanban_backlog_facade as F  # noqa: E402

APPENDABLE_ROOT = frozenset({"todo", "ready", "running", "blocked"})
TERMINAL_ROOT = frozenset({"done", "archived", "canceled"})
_STEP_MARKER = "<!-- oc:workflow_step="


def _workflow_marker(workflow, step_key):
    return "%s%s/%s -->" % (_STEP_MARKER, workflow, step_key)


def _description(card):
    return str((card.get("sections") or {}).get("DESCRIPTION") or "")


def _with_metadata(child, workflow=None):
    body = str(child.get("body") or "")
    lines = []
    if workflow is not None:
        lines.append(_workflow_marker(workflow, child["step_key"]))
    metadata = {key: child.get(key) for key in
                ("step_key", "skills", "gate", "timeout", "workspace_kind")
                if child.get(key) not in (None, [], "")}
    if metadata:
        lines.append("<!-- oc:graph_meta=%s -->" % json.dumps(
            metadata, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return "\n".join(lines + (["", body] if body else []))


def _rollback(project, unit, ids):
    failed = []
    for card_id in reversed(list(ids or [])):
        if not B.archive_card(project, unit, card_id).get("ok"):
            failed.append(card_id)
    return failed


def _existing_workflow_steps(project, unit, workflow, children):
    wanted = {child["step_key"]: _workflow_marker(workflow, child["step_key"])
              for child in children}
    found = {}
    # Archived markers are failed/canceled history, not a live graph to adopt.
    for card in B.list_cards(project, unit, include_archive=False):
        body = _description(card)
        for step_key, marker in wanted.items():
            if marker in body:
                if step_key in found and found[step_key] != card.get("id"):
                    return None, "workflow step marker is not unique: %s" % step_key
                found[step_key] = card.get("id")
    if found and set(found) != set(wanted):
        return None, "partial workflow graph exists (%d/%d); refusing to duplicate it" % (
            len(found), len(wanted))
    return found, None


def write_graph(root_id, children, *, board, root_assignee=None, mode="apply", workflow=None):
    """Create one child DAG and attach every child as a dependency of ``root_id``.

    ``mode='decompose'`` requires a Triage root and moves it to To Do.  ``append``
    preserves all existing root dependencies.  A Workflow supplies stable step
    markers, making retries dedupe safely; a partial marked graph fails closed.
    """
    try:
        project, unit = F._split(board)
    except ValueError as error:
        return {"error": str(error), "board": board, "staged": []}
    root = F.get(root_id, board=board)
    if root.get("error"):
        return {"error": "root card not found: %s" % root_id,
                "board": board, "staged": []}
    status = str(root.get("status") or "")
    rows = list(children or [])
    if not rows:
        return {"error": "empty graph", "root_id": root_id, "staged": []}

    # Retry recovery precedes the root-state gate: a successful first write moved
    # Triage → To Do, so checking mode first would reject the very retry we mean to
    # dedupe.  Durable step markers are the stronger fact here.
    if workflow is not None:
        if any(not str(row.get("step_key") or "").strip() for row in rows):
            return {"error": "workflow graph requires a step_key on every card", "staged": []}
        existing, error = _existing_workflow_steps(project, unit, workflow, rows)
        if error:
            return {"error": error, "root_id": root_id, "staged": []}
        if existing:
            ids = [existing[row["step_key"]] for row in rows]
            # Recover a crash after child promotion but before gate/root attachment.
            # Re-applying these edits is idempotent and turns a complete marked graph
            # into the exact postcondition instead of merely assuming it is complete.
            if status not in TERMINAL_ROOT:
                for index, row in enumerate(rows):
                    if row.get("gate") == "human":
                        gated = B.edit_card(project, unit, ids[index], status="Blocked")
                        if not gated.get("ok"):
                            return {"error": "workflow retry could not restore human gate: %s" %
                                             gated.get("error"), "staged": []}
                dependencies = list(dict.fromkeys(
                    [str(dep) for dep in (root.get("dependencies") or [])] + ids))
                attached = B.edit_card(
                    project, unit, root_id,
                    status="To Do" if status == "triage" else None,
                    assignee=root_assignee if status == "triage" else None,
                    deps=dependencies,
                )
                if not attached.get("ok"):
                    return {"error": "workflow retry could not attach root: %s" %
                                     attached.get("error"), "staged": []}
            return {"ok": True, "deduped": True, "root_id": root_id,
                    "board": board, "ids": ids, "tasks": existing, "staged": []}

    if status in TERMINAL_ROOT:
        return {"error": "这件活的 root 卡已是终态(%s),不能再追加子卡" % status,
                "root_id": root_id, "root_status": status, "staged": []}
    if mode == "decompose" and status != "triage":
        return {"error": "首次拆卡要求 triage root,实得 %s" % status,
                "root_id": root_id, "root_status": status, "staged": []}
    if mode == "append" and status not in APPENDABLE_ROOT:
        return {"error": "root 卡状态 %s 不支持追加" % status,
                "root_id": root_id, "root_status": status, "staged": []}

    graph_rows = []
    for row in rows:
        if not str(row.get("title") or "").strip():
            return {"error": "graph contains an empty title", "staged": []}
        deps = list(row.get("depends_on", row.get("parents")) or [])
        if any(isinstance(dep, bool) or not isinstance(dep, int)
               or dep < 0 or dep >= len(rows) for dep in deps):
            return {"error": "graph contains an invalid dependency index", "staged": []}
        graph_rows.append({"title": row.get("title"),
                           "body": _with_metadata(row, workflow),
                           "assignee": row.get("assignee"), "depends_on": deps})
    problem = _cycle_problem(graph_rows)
    if problem:
        return {"error": problem, "staged": []}

    created = B.create_graph(project, unit, graph_rows)
    if not created.get("ok"):
        return {"error": created.get("error") or "graph creation failed",
                "staged": created.get("staged") or [], "ids": created.get("ids") or []}
    ids = list(created.get("ids") or [])

    # Sticky human gates are explicit persisted Blocked cards.  Do this before
    # attaching the root, so a failure can still cleanly remove the new graph.
    for index, row in enumerate(rows):
        if row.get("gate") != "human":
            continue
        edited = B.edit_card(project, unit, ids[index], status="Blocked")
        if not edited.get("ok"):
            cleanup_failed = _rollback(project, unit, ids)
            return {"error": "human gate status failed for %s: %s" %
                             (ids[index], edited.get("error")),
                    "cleanup_failed": cleanup_failed, "staged": []}

    dependencies = list(dict.fromkeys(
        [str(dep) for dep in (root.get("dependencies") or [])] + ids))
    root_edit = B.edit_card(
        project, unit, root_id,
        status="To Do" if status == "triage" else None,
        assignee=root_assignee if status == "triage" else None,
        deps=dependencies,
    )
    if not root_edit.get("ok"):
        cleanup_failed = _rollback(project, unit, ids)
        return {"error": "root dependency update failed: %s" % root_edit.get("error"),
                "cleanup_failed": cleanup_failed, "staged": []}

    staged = [F.get(card_id, board=board) for card_id in ids]
    tasks = ({row["step_key"]: ids[index] for index, row in enumerate(rows)}
             if workflow is not None else {})
    return {"ok": True, "deduped": False, "mode": mode, "root_id": root_id,
            "root_status": F.get(root_id, board=board).get("status"),
            "board": board, "ids": ids, "tasks": tasks, "staged": staged}


def instantiate_template_graph(root_id, children, workflow, root_assignee, *, board):
    """Workflow-compatible adapter around the shared writer."""
    return write_graph(root_id, children, board=board, root_assignee=root_assignee,
                       mode="decompose", workflow=workflow)


def inspect_template_graph(root_id, workflow, *, board):
    """Read an already materialized Workflow graph without applying a newer template.

    A stable ``run_id`` identifies an instance, not the latest template revision.  On
    replay, completed graph attachment is therefore enough to adopt the durable old
    instance.  An incomplete graph is returned as such so the normal writer can repair
    a crash; duplicate markers still fail closed.
    """
    try:
        project, unit = F._split(board)
    except ValueError as error:
        return {"error": str(error), "board": board, "tasks": {}}
    root = F.get(root_id, board=board)
    if root.get("error"):
        return {"error": "root card not found: %s" % root_id,
                "board": board, "tasks": {}}
    prefix = _workflow_marker(workflow, "")[:-4]
    tasks = {}
    for card in B.list_cards(project, unit, include_archive=False):
        body = _description(card)
        for line in body.splitlines():
            line = line.strip()
            if not line.startswith(prefix) or not line.endswith(" -->"):
                continue
            step_key = line[len(prefix):-4].strip()
            if not step_key:
                continue
            if step_key in tasks and tasks[step_key] != card.get("id"):
                return {"error": "workflow step marker is not unique: %s" % step_key,
                        "board": board, "tasks": {}}
            tasks[step_key] = card.get("id")
    attached = set(str(value) for value in (root.get("dependencies") or []))
    complete = bool(tasks) and set(str(value) for value in tasks.values()) <= attached
    return {"ok": True, "complete": complete, "root_id": root_id,
            "board": board, "ids": list(tasks.values()), "tasks": tasks,
            "deduped": complete}


def _cycle_problem(rows):
    color = [0] * len(rows)

    def visit(node):
        color[node] = 1
        for parent in rows[node].get("depends_on") or []:
            if parent == node:
                return "graph contains a self dependency at index %d" % node
            if color[parent] == 1:
                return "graph dependencies contain a cycle"
            if color[parent] == 0:
                problem = visit(parent)
                if problem:
                    return problem
        color[node] = 2
        return None

    for index in range(len(rows)):
        if color[index] == 0:
            problem = visit(index)
            if problem:
                return problem
    return None
