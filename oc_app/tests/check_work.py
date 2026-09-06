"""Contract checks for the Kanboard-authoritative Work vertical slice."""

from __future__ import annotations

from copy import deepcopy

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
        row = {
            "id": task_id, "title": title, "description": description,
            "status": "todo", "dependencies": list(dependencies),
            "assignee": metadata.get("oc_assignee") or None,
            "root_task_id": metadata.get("oc_root_task_id") or None,
            "execution": {
                "mode": metadata.get("oc_execution_mode") or "manual",
                "hand": metadata.get("oc_hand") or None,
                "materials_committed": (
                    (metadata.get("oc_execution_mode") or "manual") != "automatic"
                    or metadata.get("oc_materials_committed") == "1"
                ),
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
            row["assignee"] = metadata.get("oc_assignee") or None
            row["root_task_id"] = metadata.get("oc_root_task_id") or None
            row["execution"] = {
                "mode": metadata.get("oc_execution_mode") or "manual",
                "hand": metadata.get("oc_hand") or None,
                "materials_committed": (
                    (metadata.get("oc_execution_mode") or "manual") != "automatic"
                    or metadata.get("oc_materials_committed") == "1"
                ),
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
        return {"ok": True, "task_id": task_id, "body": body, "author": author}


def check() -> None:
    store = MemoryStore()
    app = WorkApplication(
        store, actor=lambda: WorkActor("alice", allowed_projects=("demo",)),
        project_lookup=lambda slug: {"slug": slug},
        team=type("Team", (), {"resolve_assignment": staticmethod(
            lambda project, assignee: {"profile": {
                "name": assignee, "hand": "pi", "compatible_harnesses": ["pi"],
            }}
        )})(),
    )

    first = app.create_task("demo", "Prepare", description="prepare inputs")
    first_id = first["task"]["id"]
    second = app.create_task(
        "project://demo", "Execute", dependencies=[first_id],
        assignee="automation-operator", execution_mode="automatic",
    )
    second_id = second["task"]["id"]
    assert second["task"]["execution"]["hand"] == "pi"
    assert set(second["task"]["execution"]) == {
        "mode", "hand", "materials_committed",
    }
    assert second["task"]["execution"]["materials_committed"] is False
    assert app.list_tasks("demo")["board"] == "demo/_work"
    assert app.get_task("demo", first_id)["status"] == "ready"
    assert app.get_task("demo", second_id)["status"] == "todo"
    assert [row["id"] for row in app.ready_tasks("demo")["tasks"]] == [first_id]
    first_page = app.task_board(project="demo", status="ready", limit=1)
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
    }
    app.archive_task("demo", unassigned["task"]["id"])

    app.update_task("demo", first_id, root_task_id=first_id)
    app.update_task("demo", second_id, root_task_id=first_id)
    dag = app.task_dag("demo", second_id)
    assert dag["root_id"] == first_id and dag["selected_id"] == second_id
    assert {row["id"] for row in dag["cards"]} == {first_id, second_id}
    assert dag["truncated"] is False

    try:
        app.move_task("demo", second_id, "running")
    except ValueError as error:
        assert "dependencies" in str(error)
    else:
        raise AssertionError("a blocked dependency started")

    app.move_task("demo", first_id, "done")
    assert app.get_task("demo", second_id)["status"] == "ready"
    app.move_task("demo", second_id, "running")
    try:
        app.move_task("demo", second_id, "done")
    except PermissionError as error:
        assert "evidence check" in str(error)
    else:
        raise AssertionError("a user bypassed automatic completion evidence")
    store.rows["demo"][second_id]["status"] = "done"

    graph = app.task_graph("demo")
    assert graph["links"] == [{"parent": first_id, "child": second_id}]
    assert {row["id"]: row["depth"] for row in graph["cards"]} == {
        first_id: 0, second_id: 1,
    }

    third_id = app.create_task("demo", "Publish")["task"]["id"]
    app.add_dependency("demo", third_id, second_id)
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

    assert app.list_tasks("secret")["tasks"] == [], (
        "shared-team-v1 must not retain the legacy per-member project gate"
    )


def main() -> int:
    check()
    print("Work: project board, Task DAG, derived ready and shared-team access pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
