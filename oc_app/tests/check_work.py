"""Contract checks for the Work vertical slice over any WorkStore adapter."""

from __future__ import annotations

from copy import deepcopy
import json

from oc_app.modules.work.application import WorkActor, WorkApplication


class MemoryStore:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, dict]] = {}
        self.next_id = 1

    def ensure_project(self, project):
        self.rows.setdefault(project, {})
        return {"ok": True, "project": project}

    def list_tasks(self, project, *, include_archived=False):
        rows = list(self.rows.get(project, {}).values())
        if not include_archived:
            rows = [row for row in rows if row["status"] != "archived"]
        return deepcopy(rows)

    def get_task(self, project, task_id):
        value = self.rows.get(project, {}).get(str(task_id))
        return deepcopy(value) if value else None

    def create_task(self, project, *, title, description, dependencies, metadata):
        self.ensure_project(project)
        task_id = str(self.next_id)
        self.next_id += 1
        allocation = json.loads(metadata["oc_allocation_json"])
        row = {
            "id": task_id, "title": title, "description": description,
            "status": "todo", "dependencies": list(dependencies),
            "assignee": metadata.get("oc_assignee") or None,
            "allocation": allocation,
            "allocation_digest": metadata.get("oc_allocation_digest") or None,
            "plan_receipt_ref": metadata.get("oc_plan_receipt_ref") or None,
            "idempotency_key": metadata.get("oc_idempotency_key") or None,
            "execution": {
                "mode": metadata.get("oc_execution_mode") or "manual",
                "hand": metadata.get("oc_hand") or None,
                "materials_committed": (
                    (metadata.get("oc_execution_mode") or "manual") != "automatic"
                    or metadata.get("oc_materials_committed") == "1"
                ),
                "dispatchable": metadata.get("oc_dispatchable") == "1",
                "requires_default_execution": (
                    (metadata.get("oc_execution_mode") or "manual") == "automatic"
                    and allocation.get("state") == "no_team_required"
                ),
                "unattended": metadata.get("oc_unattended") == "1",
                "machine": metadata.get("oc_machine") or None,
                "agent": metadata.get("oc_agent") or None,
            },
            "revision": "1",
        }
        self.rows[project][task_id] = row
        return {"ok": True, "deduped": False, "task": deepcopy(row)}

    def update_task(self, project, task_id, *, title, description, metadata,
                    expected_revision):
        row = self.rows[project][task_id]
        if expected_revision is not None and expected_revision != row["revision"]:
            raise RuntimeError("conflict")
        if title is not None:
            row["title"] = title
        if description is not None:
            row["description"] = description
        if metadata:
            allocation = json.loads(metadata["oc_allocation_json"])
            row["assignee"] = metadata.get("oc_assignee") or None
            row["allocation"] = allocation
            row["allocation_digest"] = metadata.get("oc_allocation_digest") or None
            row["plan_receipt_ref"] = metadata.get("oc_plan_receipt_ref") or row.get("plan_receipt_ref")
            row["idempotency_key"] = metadata.get("oc_idempotency_key") or row.get("idempotency_key")
            row["execution"] = {
                "mode": metadata.get("oc_execution_mode") or "manual",
                "hand": metadata.get("oc_hand") or None,
                "materials_committed": (
                    (metadata.get("oc_execution_mode") or "manual") != "automatic"
                    or metadata.get("oc_materials_committed") == "1"
                ),
                "dispatchable": metadata.get("oc_dispatchable") == "1",
                "requires_default_execution": (
                    (metadata.get("oc_execution_mode") or "manual") == "automatic"
                    and allocation.get("state") == "no_team_required"
                ),
                "unattended": metadata.get("oc_unattended") == "1",
                "machine": metadata.get("oc_machine") or None,
                "agent": metadata.get("oc_agent") or None,
            }
        row["revision"] = str(int(row["revision"]) + 1)
        return {"ok": True, "task": deepcopy(row)}

    def move_task(self, project, task_id, *, status, expected_revision):
        row = self.rows[project][task_id]
        row["status"] = status
        row["revision"] = str(int(row["revision"]) + 1)
        return {"ok": True, "task": deepcopy(row)}

    def replace_dependencies(self, project, task_id, dependencies):
        self.rows[project][task_id]["dependencies"] = list(dependencies)
        return {"ok": True, "task": deepcopy(self.rows[project][task_id])}

    def archive_task(self, project, task_id):
        self.rows[project][task_id]["status"] = "archived"
        return {"ok": True, "task_id": task_id, "status": "archived"}

    def add_comment(self, project, task_id, body, author):
        comments = self.rows[project][task_id].setdefault("_comments", [])
        comments.append({"comment_id": str(len(comments) + 1), "author": author,
                         "body": body, "created_at": None})
        return {"ok": True, "comment_id": comments[-1]["comment_id"]}

    def list_comments(self, project, task_id):
        return deepcopy(self.rows[project][task_id].get("_comments", []))


def check(store=None) -> None:
    """Run the Work contract against *store* (in-memory by default)."""
    store = MemoryStore() if store is None else store
    app = WorkApplication(
        store, actor=lambda: WorkActor("alice", founder=True, allowed_projects=("demo",)),
        project_lookup=lambda slug: {"slug": slug},
        team=type("Team", (), {"resolve_assignment": staticmethod(
            lambda project, assignee: {"profile": {
                "name": assignee, "hand": "pi", "compatible_harnesses": ["pi"],
            }}
        )})(),
    )

    first = app.create_task("demo", "Prepare", description="prepare inputs")
    first_id = first["task"]["id"]
    # A collaborator must be able to read back what the other side wrote.
    app.add_comment("demo", first_id, "  review requested  ")
    app.add_comment("demo", first_id, "approved")
    thread = app.list_comments("project://demo", first_id)
    assert thread["count"] == 2 and thread["task_id"] == first_id
    assert [(c["author"], c["body"]) for c in thread["comments"]] == [
        ("alice", "review requested"), ("alice", "approved"),
    ]
    try:
        app.list_comments("demo", "999")
    except KeyError:
        pass
    else:
        raise AssertionError("comments of a missing Task were listed")
    second = app.create_task(
        "project://demo", "Execute", dependencies=[first_id],
        assignee="automation-operator", execution_mode="automatic",
    )
    second_id = second["task"]["id"]
    assert second["task"]["execution"]["hand"] == "pi"
    assert set(second["task"]["execution"]) == {
        "mode", "hand", "materials_committed", "dispatchable",
        "requires_default_execution", "unattended", "machine", "agent",
    }
    assert second["task"]["execution"]["unattended"] is False
    assert second["task"]["execution"]["materials_committed"] is False
    assert app.list_tasks("demo")["board"] == "demo/_work"
    assert app.get_task("demo", first_id)["status"] == "ready"
    assert app.get_task("demo", second_id)["status"] == "todo"
    assert [row["id"] for row in app.ready_tasks("demo")["tasks"]] == [first_id]
    root_board = app.task_board(project="demo", status="todo", limit=20)
    assert root_board["level"] == "root"
    assert [row["id"] for row in root_board["tasks"]] == [second_id]
    first_page = app.task_board(project="demo", status="ready", limit=1, level="all")
    assert first_page["level"] == "all"
    assert first_page["tasks"][0]["project"] == "demo"

    try:
        app.create_task("demo", "Legacy routed", assignee="automation-operator",
                        execution_mode="automatic", lane_ref="beijing-pi")
    except ValueError as error:
        assert "no longer accept" in str(error)
    else:
        raise AssertionError("an automatic Task accepted legacy physical routing")

    unassigned = app.create_task("demo", "Unassigned", execution_mode="automatic")
    assert unassigned["task"]["assignee"] is None
    assert unassigned["task"]["execution"] == {
        "mode": "automatic", "hand": None, "materials_committed": False,
        "dispatchable": False, "requires_default_execution": False,
        "unattended": False, "machine": None, "agent": None,
    }
    app.archive_task("demo", unassigned["task"]["id"])

    dag = app.task_dag("demo", second_id)
    assert dag["root_id"] == second_id and dag["selected_id"] == second_id
    assert {row["id"] for row in dag["cards"]} == {first_id, second_id}
    assert dag["truncated"] is False
    projected = {row["id"]: row["dag"] for row in app.list_tasks("demo")["tasks"]}
    assert projected[first_id] == {
        "root_id": second_id, "root_ids": [second_id], "role": "task", "size": 2,
    }
    assert projected[second_id] == {
        "root_id": second_id, "root_ids": [second_id], "role": "root", "size": 2,
    }

    try:
        app.move_task("demo", second_id, "running")
    except ValueError as error:
        assert "dependencies" in str(error)
    else:
        raise AssertionError("a blocked dependency started")

    app.move_task("demo", first_id, "done")
    assert app.get_task("demo", second_id)["status"] == "ready"
    assert [row["id"] for row in app.task_board(
        project="demo", status="ready",
    )["tasks"]] == [second_id], "a mutation must invalidate the Root-board read window"
    app.move_task("demo", second_id, "running")
    try:
        app.move_task("demo", second_id, "done")
    except PermissionError as error:
        assert "submit-task" in str(error)
    else:
        raise AssertionError("a user bypassed automatic completion evidence")
    store.move_task("demo", second_id, status="done", expected_revision=None)

    graph = app.task_graph("demo")
    assert graph["links"] == [{"parent": first_id, "child": second_id}]
    assert {row["id"]: row["depth"] for row in graph["cards"]} == {
        first_id: 0, second_id: 1,
    }

    third_id = app.create_task("demo", "Publish")["task"]["id"]
    app.add_dependency("demo", third_id, second_id)
    assert app.task_dag("demo", first_id)["root_id"] == third_id
    try:
        app.add_dependency("demo", first_id, third_id)
    except ValueError as error:
        assert "cycle" in str(error)
    else:
        raise AssertionError("a cyclic dependency was accepted")

    try:
        app.archive_task("demo", second_id)
    except ValueError as error:
        assert third_id in str(error)
    else:
        raise AssertionError("a referenced Task was archived")

    app.remove_dependency("demo", third_id, second_id)
    assert app.archive_task("demo", second_id)["status"] == "archived"

    common = app.create_task("fanout", "Shared prerequisite")["task"]["id"]
    left = app.create_task("fanout", "Left outcome", dependencies=[common])["task"]["id"]
    right = app.create_task("fanout", "Right outcome", dependencies=[common])["task"]["id"]
    membership = {row["id"]: row["dag"] for row in app.list_tasks("fanout")["tasks"]}
    assert membership[common]["role"] == "shared"
    assert membership[common]["root_ids"] == [left, right]
    try:
        app.task_dag("fanout", common)
    except RuntimeError as error:
        assert "multiple Root Tasks" in str(error)
    else:
        raise AssertionError("an ambiguous fan-out Task silently selected one Root")
    assert app.task_dag("fanout", left)["root_id"] == left

    live = app.create_task("archive-dag", "Still active")["task"]["id"]
    archived_downstream = app.create_task(
        "archive-dag", "Archived outcome", dependencies=[live],
    )["task"]["id"]
    app.archive_task("archive-dag", archived_downstream)
    assert app.get_task("archive-dag", live)["dag"] == {
        "root_id": live, "root_ids": [live], "role": "root", "size": 1,
    }, "an archived downstream Task must not change a live Task's DAG identity"
    assert app.get_task("archive-dag", archived_downstream)["dag"]["root_id"] == archived_downstream
    archived_dag = app.task_dag("archive-dag", archived_downstream)
    assert archived_dag["root_id"] == archived_downstream
    assert archived_dag["selected_id"] == archived_downstream
    assert {row["id"] for row in archived_dag["cards"]} == {
        live, archived_downstream,
    }, "a direct archived Root link must reopen its complete historical DAG"

    assert app.list_tasks("secret")["tasks"] == [], (
        "tenant-access-v2 must deny a Project outside the caller's explicit scope"
    )


def main() -> int:
    check()
    print("Work: project board, Task DAG, derived ready and scoped Project access pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
