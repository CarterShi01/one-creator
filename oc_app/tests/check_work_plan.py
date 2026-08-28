"""Pure WorkPlan DAG and application orchestration receipts."""

from contextlib import contextmanager

from oc_app.modules.work_plan.application import PlanningActor, WorkPlanApplication
from oc_app.modules.work_plan.domain import normalize_tasks
from oc_app.modules.work_plan.adapters import backlog, graph


class FakeWorkItems:
    def __init__(self) -> None:
        self.item = {
            "ref": "workitem://demo/wi-1",
            "project_ref": "project://demo",
            "status": "active",
            "created_by_ref": "principal://alice",
            "runtime": {
                "binding_state": "bound",
                "board_ref": "kanban://demo/wi-1",
                "root_card_ref": "kanban://demo/wi-1/root",
            },
            "execution_policy": {
                "coordinator_role_ref": "agent://planner",
                "workflow_ref": "workflow://delivery",
                "tool_policy": {"version": 1, "filesystem": "workspace-write",
                                "shell": True, "network": False},
            },
        }
        self.planner = None

    def get_workitem(self, _ref: str) -> dict:
        return dict(self.item)

    def list_workitems(self, _project: str | None = None) -> dict:
        return {"workitems": [dict(self.item)]}

    def record_planner(self, **command) -> dict:
        self.planner = command
        return {"ok": True, "revision": 2}


class FakeProfiles:
    def role_names(self) -> set[str]:
        return {"planner", "builder"}


class FakeStore:
    def __init__(self) -> None:
        self.written = None
        self.status = None

    def configure(self) -> None: pass
    def get(self, card_id, *, board):
        return {"id": card_id, "board": board, "status": "triage"}
    def list_cards(self, *, board, status, limit):
        return [{"id": "root", "board": board, "status": status or "triage"}][:limit]
    def reassign(self, card_id, assignee, *, board):
        return {"ok": True, "id": card_id, "assignee": assignee, "board": board}
    def subgraph(self, card_id, *, board, limit):
        return {"root": card_id, "board": board, "limit": limit}
    def write_graph(self, root_id, children, **facts):
        self.written = (root_id, children, facts)
        return {"ok": True, "root_id": root_id, "ids": ["child"]}
    def set_status(self, card_id, status, *, board):
        self.status = (card_id, status, board)
        return {"ok": True}
    def find_by_created_by(self, marker, *, board, include_archived=True): return []
    def ensure_board(self, board): return {"ok": True}
    def create_card(self, title, **facts): return {"ok": True, "id": "root-created"}


class ManyStore(FakeStore):
    """A board where one entire column falls just beyond the global cap."""

    def __init__(self) -> None:
        super().__init__()
        self.cards = [
            *({"id": f"triage-{index}", "board": "demo/wi-1", "status": "triage"}
              for index in range(250)),
            *({"id": f"running-{index}", "board": "demo/wi-1", "status": "running"}
              for index in range(250)),
            {"id": "done-overflow", "board": "demo/wi-1", "status": "done"},
        ]

    def list_cards(self, *, board, status, limit):
        rows = [row for row in self.cards if row["board"] == board
                and (status is None or row["status"] == status)]
        return rows[:limit]


def _raises(callable_, contains: str) -> None:
    try:
        callable_()
    except (ValueError, PermissionError) as error:
        assert contains in str(error)
        return
    raise AssertionError(f"expected failure containing {contains!r}")


class FakeKanboard:
    def __init__(self, column_id: int = 1) -> None:
        self.task = {"id": 7, "project_id": 9, "column_id": column_id, "swimlane_id": 1}
        self.metadata = {"oc_status": "triage"}
        self.moves = []

    def get_all_projects(self): return [{"id": 9, "name": "demo/wi-1"}]
    def get_task(self, task_id): return dict(self.task) if int(task_id) == 7 else None
    def get_columns(self, project_id):
        return [{"id": 1, "title": "Backlog"}, {"id": 2, "title": "Ready"}]
    def get_task_metadata(self, task_id): return dict(self.metadata)
    def save_task_metadata(self, task_id, values): self.metadata.update(values); return True
    def get_all_task_links(self, task_id): return []
    def move_task_position(self, **values): self.moves.append(values); return True


def _check_same_column_state_transition() -> None:
    fake = FakeKanboard(column_id=1)

    @contextmanager
    def use_fake():
        yield fake

    original = backlog.client
    backlog.client = use_fake
    try:
        changed = backlog.edit_card("demo", "wi-1", "7", status="To Do")
        assert changed["ok"] is True
        assert fake.metadata["oc_status"] == "todo"
        assert fake.moves == [], "triage→todo shares Backlog and must not make a false no-op move"
        fake.task["column_id"] = 2
        changed = backlog.edit_card("demo", "wi-1", "7", status="To Do")
        assert changed["ok"] is True and len(fake.moves) == 1
    finally:
        backlog.client = original


def _check_graph_promotes_staged_children() -> None:
    states = {"root": "triage"}
    edits = []
    written = []

    def get(card_id, *, board):
        return {"id": card_id, "board": board, "status": states.get(card_id, "triage"),
                "dependencies": []}

    def create_graph(_project, _unit, children):
        written.extend(children)
        states.update({"child": "triage", "gate": "triage"})
        return {"ok": True, "ids": ["child", "gate"]}

    def edit_card(_project, _unit, card_id, status=None, **_facts):
        edits.append((card_id, status))
        if status:
            states[card_id] = {"To Do": "todo", "Blocked": "blocked"}[status]
        return {"ok": True}

    originals = (graph.F._split, graph.F.get, graph.B.create_graph,
                 graph.B.edit_card, graph.B.archive_card)
    graph.F._split = lambda _board: ("demo", "wi-1")
    graph.F.get = get
    graph.B.create_graph = create_graph
    graph.B.edit_card = edit_card
    graph.B.archive_card = lambda *_args, **_kwargs: {"ok": True}
    try:
        result = graph.write_graph(
            "root",
            [{"title": "run", "skills": ["external-bridge"]},
             {"title": "ask", "gate": "human"}],
            board="demo/wi-1", mode="decompose",
        )
        assert result["ok"] is True
        assert written[0]["skills"] == ["external-bridge"]
        assert edits == [("child", "To Do"), ("gate", "Blocked"), ("root", "To Do")]
        assert [row["status"] for row in result["staged"]] == ["todo", "blocked"]
        assert result["root_status"] == "todo"
    finally:
        (graph.F._split, graph.F.get, graph.B.create_graph,
         graph.B.edit_card, graph.B.archive_card) = originals


def main() -> int:
    _check_same_column_state_transition()
    _check_graph_promotes_staged_children()
    _raises(lambda: normalize_tasks([{"title": "a", "parents": [1]}, {"title": "b", "parents": [0]}]), "cycle")
    _raises(lambda: normalize_tasks([{"title": "a"}], workflow="delivery"), "step_key")
    rows = normalize_tasks([{"step_key": "build", "title": "Build", "assignee": "builder"}], workflow="delivery")
    assert rows[0]["depends_on"] == []

    workitems, store = FakeWorkItems(), FakeStore()
    app = WorkPlanApplication(
        store, workitems, FakeProfiles(),
        actor=lambda: PlanningActor("alice", allowed_projects=("demo",)),
    )
    committed = app.commit_plan(
        workitems.item["ref"], rows, planner_ref="agent://planner",
        workflow_ref="workflow://delivery",
    )
    assert committed["ok"] and store.written[2]["mode"] == "decompose"
    assert workitems.planner["planner_ref"] == "agent://planner"
    assert app.card_context("root", "demo/wi-1")["tool_policy"]["filesystem"] == "workspace-write"
    assert app.project_board_summary("demo")["boards"] == ["demo/wi-1"]
    board = app.board_summary("demo/wi-1")
    assert board["truncated"] == {name: False for name in (
        "triage", "todo", "ready", "running", "blocked", "done")}
    batch = app.board_summaries(["demo/wi-1", "demo/wi-1"])
    assert batch["count"] == 1 and batch["boards"][0]["board"] == "demo/wi-1"
    execution = app.workitem_execution_views([workitems.item])[workitems.item["ref"]]
    assert execution["state"] == "ready"
    assert execution["summary"] == {
        "total": 1, "done": 0, "running": 0, "blocked": 0, "ready": 1, "complete": True,
    }

    # A whole-board cap must identify only the affected column. Marking all
    # columns incomplete makes the six-column board useless; marking none
    # would silently turn an unobserved card into "zero done".
    many = WorkPlanApplication(
        ManyStore(), workitems, FakeProfiles(),
        actor=lambda: PlanningActor("alice", allowed_projects=("demo",)),
    ).board_summary("demo/wi-1", limit=500)
    assert many["count"] == 500
    assert many["truncated"] == {
        "triage": False, "todo": False, "ready": False,
        "running": False, "blocked": False, "done": True,
    }
    assert WorkPlanApplication(
        ManyStore(), workitems, FakeProfiles(),
        actor=lambda: PlanningActor("alice", allowed_projects=("demo",)),
    ).board_summary("demo/wi-1", status="done", limit=1)["truncated"] is False
    assert app.set_card_status("root", "running", board="demo/wi-1")["ok"]
    manifest = {
        **workitems.item, "id": "wi-1", "title": "Deliver", "objective": "Ship it",
        "success_criteria": ["It ships"], "constraints": [],
        "runtime": {"binding_state": "pending", "board_ref": "kanban://demo/wi-1",
                    "root_card_ref": None},
        "work_unit_ref": "work://demo/wi-1",
    }
    bound = app.provision_root(
        manifest,
        lambda current, **binding: {**current, "runtime": {**current["runtime"], **binding}},
    )
    assert bound["runtime"]["binding_state"] == "bound"
    assert bound["runtime"]["root_card_ref"].endswith("/root-created")
    _raises(lambda: app.reassign_card("root", "unknown", "demo/wi-1"), "declared Team Role")

    denied = WorkPlanApplication(
        store, workitems, FakeProfiles(), actor=lambda: PlanningActor("mallory")
    )
    _raises(lambda: denied.board_summary("demo/wi-1"), "not scoped")
    print("oc_app WorkPlan: DAG, role, scope and commit orchestration pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
