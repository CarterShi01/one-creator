"""Contract checks for the Work vertical slice over any WorkStore adapter."""

from __future__ import annotations

from copy import deepcopy
import json

from oc_app.kernel.references import task_context_ref, task_ref
from oc_app.modules.work.application import WorkActor, WorkApplication


class MemoryStore:
    """A WorkStore with global Task ids and an optional Project per Task."""

    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}
        self.next_id = 1

    def list_tasks(self, *, include_archived=False):
        rows = list(self.rows.values())
        if not include_archived:
            rows = [row for row in rows if row["status"] != "archived"]
        return deepcopy([self._public(row) for row in rows])

    def get_task(self, task_id):
        value = self.rows.get(str(task_id))
        return deepcopy(self._public(value)) if value else None

    @staticmethod
    def _public(row):
        return {key: value for key, value in row.items() if not key.startswith("_")}

    def create_task(self, *, project, title, description, dependencies, metadata, affair_root_id=None):
        task_id = str(self.next_id)
        self.next_id += 1
        allocation = json.loads(metadata["oc_allocation_json"])
        row = {
            "id": task_id, "ref": task_ref(task_id), "context_ref": task_context_ref(task_id),
            "project": project, "title": title, "description": description,
            "status": "todo", "dependencies": list(dependencies),
            "dependency_edges": [{"depends_on": str(value), "scope": "task"} for value in dependencies],
            "affair_root_id": affair_root_id or task_id,
            "context_bindings": json.loads(metadata.get("oc_context_bindings_json") or "[]"),
            "plan_pending": metadata.get("oc_plan_pending") or None,
            "affair_control": metadata.get("oc_affair_control") or None,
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
                "unattended": metadata.get("oc_unattended") == "1",
                "machine": metadata.get("oc_machine") or None,
                "agent": metadata.get("oc_agent") or None,
            },
            "revision": "1",
        }
        self.rows[task_id] = row
        return {"ok": True, "deduped": False, "task": deepcopy(self._public(row))}

    def update_task(self, task_id, *, title, description, metadata, expected_revision):
        row = self.rows[task_id]
        if expected_revision is not None and expected_revision != row["revision"]:
            raise RuntimeError("conflict")
        if title is not None:
            row["title"] = title
        if description is not None:
            row["description"] = description
        if metadata:
            if "oc_plan_pending" in metadata:
                row["plan_pending"] = metadata["oc_plan_pending"] or None
            if "oc_affair_control" in metadata:
                row["affair_control"] = metadata["oc_affair_control"] or None
            if "oc_context_bindings_json" in metadata:
                row["context_bindings"] = json.loads(metadata["oc_context_bindings_json"])
        if metadata and "oc_allocation_json" in metadata:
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
                "unattended": metadata.get("oc_unattended") == "1",
                "machine": metadata.get("oc_machine") or None,
                "agent": metadata.get("oc_agent") or None,
            }
        row["revision"] = str(int(row["revision"]) + 1)
        return {"ok": True, "task": deepcopy(self._public(row))}

    def move_task(self, task_id, *, status, expected_revision):
        row = self.rows[task_id]
        row["status"] = status
        row["revision"] = str(int(row["revision"]) + 1)
        return {"ok": True, "task": deepcopy(self._public(row))}

    def replace_dependencies(self, task_id, dependencies, *, dependency_edges=None, expected_revision=None):
        if expected_revision is not None and str(expected_revision) != str(self.rows[task_id]["revision"]):
            raise RuntimeError("revision conflict")
        self.rows[task_id]["dependencies"] = list(dependencies)
        self.rows[task_id]["dependency_edges"] = deepcopy(dependency_edges) if dependency_edges is not None else [
            {"depends_on": str(value), "scope": "task"} for value in dependencies]
        self.rows[task_id]["revision"] = str(int(self.rows[task_id]["revision"]) + 1)
        return {"ok": True, "task": deepcopy(self._public(self.rows[task_id]))}

    def archive_task(self, task_id):
        self.rows[task_id]["status"] = "archived"
        return {"ok": True, "task_id": task_id, "status": "archived"}

    def archive_affair(self, task_id, *, expected_revision):
        if self.rows[task_id]["revision"] != expected_revision:
            raise RuntimeError("revision conflict")
        identifiers = {row["id"] for row in self.rows.values() if row["affair_root_id"] == task_id}
        if any(set(row["dependencies"]) & identifiers for row in self.rows.values()
               if row["id"] not in identifiers and row["status"] != "archived"):
            raise ValueError("affair is still required by another active Task")
        for identity in identifiers:
            self.rows[identity]["status"] = "archived"
        return {"ok": True, "task_id": task_id, "status": "archived", "archived_tasks": sorted(identifiers)}

    def add_comment(self, task_id, body, author):
        comments = self.rows[task_id].setdefault("_comments", [])
        comments.append({"comment_id": str(len(comments) + 1), "author": author,
                         "body": body, "created_at": None})
        return {"ok": True, "comment_id": comments[-1]["comment_id"]}

    def list_comments(self, task_id):
        return deepcopy(self.rows[task_id].get("_comments", []))


def _resolve_assignment(project, assignee):
    # Like Team: a Task without a Project accepts only Profiles for every Project.
    if project is None and assignee == "demo-only":
        raise ValueError(f"{assignee} applies only to one Project, not to every Project")
    return {"profile": {"name": assignee, "hand": "pi", "compatible_harnesses": ["pi"]}}


def check(store=None) -> None:
    """Run the Work contract against *store* (in-memory by default)."""
    store = MemoryStore() if store is None else store
    app = WorkApplication(
        store, actor=lambda: WorkActor("alice", founder=True, allowed_projects=("demo",)),
        project_lookup=lambda slug: {"slug": slug},
        team=type("Team", (), {"resolve_assignment": staticmethod(_resolve_assignment)})(),
    )

    first = app.create_task("Prepare", project="demo", description="prepare inputs")
    first_id = first["task"]["id"]
    assert first["task"]["ref"] == f"work://task/{first_id}"
    assert first["task"]["context_ref"] == f"work://task/{first_id}/context"
    # A collaborator must be able to read back what the other side wrote.
    app.add_comment(first_id, "  review requested  ", project="demo")
    app.add_comment(first_id, "approved")
    thread = app.list_comments(first_id, project="project://demo")
    assert thread["count"] == 2 and thread["task_id"] == first_id
    assert thread["project"] == "demo"
    assert [(c["author"], c["body"]) for c in thread["comments"]] == [
        ("alice", "review requested"), ("alice", "approved"),
    ]
    assert {c["via"] for c in thread["comments"]} == {None}
    # 02-22: a comment written through an Agent connection names that Agent.
    app.credential = lambda: {"kind": "oauth_mcp", "label": "Claude Code", "client_id": "c1"}
    app.add_comment(first_id, "done on my side")
    app.credential = lambda: {"kind": "app_session", "label": "laptop"}
    app.add_comment(first_id, "thanks")
    app.credential = None
    latest = app.list_comments(first_id)["comments"][-2:]
    assert [(c["author"], c["via"]) for c in latest] == [("alice", "Claude Code"), ("alice", None)]
    for missing in (lambda: app.list_comments("999"),
                    lambda: app.list_comments(first_id, project="other"),
                    lambda: app.list_comments(first_id, project="none")):
        try:
            missing()
        except KeyError:
            pass
        else:
            raise AssertionError("comments of a missing or mismatched Task were listed")
    second = app.create_task(
        "Execute", project="project://demo", dependencies=[first_id],
        assignee="automation-operator", execution_mode="automatic",
    )
    second_id = second["task"]["id"]
    assert second["task"]["execution"]["hand"] == "pi"
    assert set(second["task"]["execution"]) == {
        "mode", "hand", "materials_committed", "dispatchable",
        "unattended", "machine", "agent",
    }
    assert second["task"]["execution"]["unattended"] is False
    assert second["task"]["execution"]["materials_committed"] is False
    assert app.list_tasks(project="demo")["project"] == "demo"
    assert app.get_task(first_id)["status"] == "ready"
    assert app.get_task(second_id, project="demo")["status"] == "todo"
    assert [row["id"] for row in app.list_tasks(project="demo", ready=True)["tasks"]] == [first_id]
    root_board = app.task_board(project="demo", status="todo", limit=20)
    assert root_board["level"] == "root"
    assert [row["id"] for row in root_board["tasks"]] == [second_id]
    first_page = app.task_board(project="demo", status="ready", limit=1, level="all")
    assert first_page["level"] == "all"
    assert first_page["tasks"][0]["project"] == "demo"

    unassigned = app.create_task("Unassigned", project="demo", execution_mode="automatic")
    assert unassigned["task"]["assignee"] is None
    assert unassigned["task"]["execution"] == {
        "mode": "automatic", "hand": None, "materials_committed": False,
        "dispatchable": False,
        "unattended": False, "machine": None, "agent": None,
    }
    app.archive_task(unassigned["task"]["id"])

    dag = app.task_dag(second_id)
    assert dag["root_id"] == second_id and dag["selected_id"] == second_id
    assert dag["project"] == "demo"
    assert {row["id"] for row in dag["cards"]} == {second_id}
    assert dag["external_prerequisites"][0]["id"] == first_id
    assert dag["truncated"] is False
    projected = {row["id"]: row["dag"] for row in app.list_tasks(project="demo")["tasks"]}
    assert projected[first_id] == {
        "root_id": first_id, "root_ids": [first_id], "role": "root", "size": 1,
    }
    assert projected[second_id] == {
        "root_id": second_id, "root_ids": [second_id], "role": "root", "size": 1,
    }

    try:
        app.move_task(second_id, "running")
    except ValueError as error:
        assert "dependencies" in str(error)
    else:
        raise AssertionError("a blocked dependency started")

    app.move_task(first_id, "done", project="demo")
    assert app.get_task(second_id)["status"] == "ready"
    assert [row["id"] for row in app.task_board(
        project="demo", status="ready",
    )["tasks"]] == [second_id], "a mutation must invalidate the Root-board read window"
    app.move_task(second_id, "running")
    try:
        app.move_task(second_id, "done")
    except PermissionError as error:
        assert "submit-task" in str(error)
    else:
        raise AssertionError("a user bypassed automatic completion evidence")
    store.move_task(second_id, status="done", expected_revision=None)

    graph = app.task_graph(project="demo")
    assert graph["links"] == [{"parent": first_id, "child": second_id, "scope": "task", "derived": False}]
    assert {row["id"]: row["depth"] for row in graph["cards"]} == {
        first_id: 0, second_id: 1,
    }

    third_id = app.create_task("Publish", project="demo")["task"]["id"]
    app.add_dependency(third_id, second_id)
    assert app.task_dag(first_id)["root_id"] == first_id
    try:
        app.add_dependency(first_id, third_id)
    except ValueError as error:
        assert "unfinished" in str(error)
    else:
        raise AssertionError("a cyclic dependency was accepted")

    try:
        app.archive_task(second_id)
    except ValueError as error:
        assert third_id in str(error)
    else:
        raise AssertionError("a referenced Task was archived")

    # Separate affairs may now share a prerequisite without changing identity.
    other_id = app.create_task("Another affair", project="demo")["task"]["id"]
    app.add_dependency(other_id, second_id)
    assert app.get_task(other_id)["dag"]["root_id"] == other_id
    assert app.get_task(second_id)["dag"]["root_id"] == second_id
    app.add_dependency(other_id, third_id)  # depending on the affair's final Task is fine
    app.remove_dependency(other_id, third_id)
    app.archive_task(other_id)

    app.remove_dependency(third_id, second_id, project="demo")
    assert app.archive_task(second_id)["status"] == "archived"

    # ADR 0156: a Task may have no Project; it joins the same DAG and listings.
    loose = app.create_task("Write the launch note", description="no Project yet")["task"]
    loose_id = loose["id"]
    assert loose["project"] is None and loose["ref"] == f"work://task/{loose_id}"
    assert app.create_task("Explicitly none", project="none")["task"]["project"] is None
    unscoped = app.list_tasks(project="none")
    assert unscoped["project"] == "none"
    assert {row["project"] for row in unscoped["tasks"]} == {None}
    assert loose_id in {row["id"] for row in unscoped["tasks"]}
    assert loose_id not in {row["id"] for row in app.list_tasks(project="demo")["tasks"]}
    everything = app.list_tasks()
    assert everything["project"] is None
    assert {loose_id, first_id, third_id} <= {row["id"] for row in everything["tasks"]}
    assert app.get_task(loose_id, project="none")["id"] == loose_id
    try:
        app.get_task(loose_id, project="demo")
    except KeyError:
        pass
    else:
        raise AssertionError("a Task without a Project matched a Project filter")
    # Dependencies may join a Project Task and a Task without a Project.
    app.add_dependency(loose_id, third_id)
    assert app.get_task(loose_id)["dependencies"] == [third_id]
    assert app.task_dag(third_id)["root_id"] == third_id
    updated = app.update_task(loose_id, title="Write and send the launch note")["task"]
    assert updated["title"] == "Write and send the launch note" and updated["project"] is None
    unscoped_board = app.task_board(project="none", status="todo")
    assert [row["id"] for row in unscoped_board["tasks"]] == [loose_id]
    assert unscoped_board["project"] == "none"
    try:
        app.create_task("Project-only Profile", execution_mode="automatic",
                        assignee="demo-only")
    except ValueError as error:
        assert "every Project" in str(error)
    else:
        raise AssertionError("a Task without a Project accepted a Project-only Profile")

    common = app.create_task("Shared prerequisite", project="fanout")["task"]["id"]
    left = app.create_task("Left outcome", project="fanout", dependencies=[common])["task"]["id"]
    right = app.create_task("Right outcome", project="fanout", dependencies=[common])["task"]["id"]
    membership = {row["id"]: row["dag"] for row in app.list_tasks(project="fanout")["tasks"]}
    assert membership[common]["role"] == "root"
    assert membership[common]["root_ids"] == [common]
    assert app.task_dag(common)["root_id"] == common
    assert app.task_dag(left)["root_id"] == left
    assert common not in {row["id"] for row in app.list_tasks()["tasks"]}, (
        "an unfiltered listing covers only the caller's visible Projects"
    )

    live = app.create_task("Still active", project="archive-dag")["task"]["id"]
    archived_downstream = app.create_task(
        "Archived outcome", project="archive-dag", dependencies=[live],
    )["task"]["id"]
    app.archive_task(archived_downstream)
    assert app.get_task(live)["dag"] == {
        "root_id": live, "root_ids": [live], "role": "root", "size": 1,
    }, "an archived downstream Task must not change a live Task's DAG identity"
    assert app.get_task(archived_downstream)["dag"]["root_id"] == archived_downstream
    archived_dag = app.task_dag(archived_downstream)
    assert archived_dag["root_id"] == archived_downstream
    assert archived_dag["selected_id"] == archived_downstream
    assert {row["id"] for row in archived_dag["cards"]} == {
        archived_downstream,
    }, "a direct archived Root link must reopen its complete historical DAG"

    assert app.list_tasks(project="secret")["tasks"] == [], (
        "tenant-access-v2 must deny a Project outside the caller's explicit scope"
    )


def main() -> int:
    check()
    print("Work: Tasks with and without a Project, Task DAG, derived ready and scoped access pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
