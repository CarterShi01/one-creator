"""WorkPlan queries and Card-DAG command orchestration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from oc_app.modules.workitem.api import WorkItemAPI

from ..domain import normalize_tasks, parse_board
from .ports import PlanStore, ProfileCatalog


@dataclass(frozen=True, slots=True)
class PlanningActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()


@dataclass(slots=True)
class WorkPlanApplication:
    store: PlanStore
    workitem_api: WorkItemAPI
    profiles: ProfileCatalog
    actor: Callable[[], PlanningActor]

    def card_context(self, card_id: str, board: str) -> dict:
        self._authorize_board(board)
        self.store.configure()
        card = dict(self.store.get(card_id, board=board))
        project, _unit = parse_board(board)
        for item in self.workitem_api.list_workitems(project).get("workitems", []):
            bound = str((item.get("runtime") or {}).get("board_ref") or "").removeprefix("kanban://")
            if item.get("status") != "active" or bound != board:
                continue
            tool_policy = (item.get("execution_policy") or {}).get("tool_policy")
            if isinstance(tool_policy, dict):
                card["tool_policy"] = dict(tool_policy)
            break
        return card

    def board_summary(self, board: str, *, status: str | None = None, limit: int = 200) -> dict:
        self._authorize_board(board)
        self.store.configure()
        bounded = max(1, min(int(limit), 500))
        # Read one extra row so "500 returned" does not get mistaken for
        # "exactly 500 exist". When a whole-board query is truncated, identify
        # the affected columns with small status-scoped probes; marking every
        # column truncated would be safe but too noisy to help a person.
        found = self.store.list_cards(board=board, status=status, limit=bounded + 1)
        rows = found[:bounded]
        if status is not None:
            truncated: bool | dict[str, bool] = len(found) > bounded
        elif len(found) <= bounded:
            truncated = {name: False for name in ("triage", "todo", "ready", "running", "blocked", "done")}
        else:
            visible = {name: sum(1 for row in rows if row.get("status") == name)
                       for name in ("triage", "todo", "ready", "running", "blocked", "done")}
            truncated = {
                name: len(self.store.list_cards(
                    board=board, status=name, limit=visible[name] + 1
                )) > visible[name]
                for name in visible
            }
        return {"board": board, "count": len(rows), "cards": rows, "truncated": truncated}

    def board_summaries(self, boards: list[str], *, limit_per_board: int = 500) -> dict:
        """One request for an explicit, caller-authorized set of boards.

        This is a transport-efficient query, not a stored read model: every
        summary is assembled from WorkPlan authority at request time.
        """
        unique = list(dict.fromkeys(str(board).strip() for board in boards if str(board).strip()))
        if len(unique) > 128:
            raise ValueError("at most 128 boards may be queried")
        return {
            "boards": [self.board_summary(board, limit=limit_per_board) for board in unique],
            "count": len(unique),
        }

    def workitem_execution_views(self, items: list[dict]) -> dict[str, dict]:
        """Derive WorkItem execution semantics once, inside OC App authority."""
        by_board: dict[str, dict] = {}
        for manifest in items:
            board = str((manifest.get("runtime") or {}).get("board_ref") or "").removeprefix("kanban://")
            if not board or board in by_board:
                continue
            try:
                by_board[board] = self.board_summary(board, limit=500)
            except Exception:
                by_board[board] = {"unavailable": True, "cards": [], "truncated": True}

        result: dict[str, dict] = {}
        for manifest in items:
            ref = str(manifest.get("ref") or "")
            board = str((manifest.get("runtime") or {}).get("board_ref") or "").removeprefix("kanban://")
            summary = by_board.get(board)
            if not board or summary is None:
                result[ref] = self._execution_view(manifest, [], complete=True)
            elif summary.get("unavailable"):
                result[ref] = {
                    "state": "unknown",
                    "summary": {"total": None, "done": None, "running": None, "blocked": None, "ready": None, "complete": False},
                    "current_role_refs": None,
                    "current_hand_refs": None,
                    "exceptions": [{"kind": "graph-unavailable", "count": 1, "summary": "执行图暂不可达"}],
                }
            else:
                truncated = summary.get("truncated")
                complete = not (truncated is True or (isinstance(truncated, dict) and any(truncated.values())))
                result[ref] = self._execution_view(manifest, list(summary.get("cards") or []), complete=complete)
        return result

    @staticmethod
    def _execution_view(manifest: dict, cards: list[dict], *, complete: bool) -> dict:
        counts = {name: sum(1 for card in cards if card.get("status") == name)
                  for name in ("done", "running", "blocked", "ready", "todo", "triage")}
        total = len(cards)
        ready = counts["ready"] + counts["todo"] + counts["triage"]
        business = str(manifest.get("status") or "active")
        state = "completed" if business == "accepted" else "canceled" if business == "canceled" \
            else "blocked" if counts["blocked"] else "running" if counts["running"] \
            else "awaiting-acceptance" if total and counts["done"] == total \
            else "ready" if ready else "pending"
        assignees = list(dict.fromkeys(str(card.get("assignee") or "") for card in cards if card.get("assignee")))
        return {
            "state": state,
            "summary": {"total": total, "done": counts["done"], "running": counts["running"],
                        "blocked": counts["blocked"], "ready": ready, "complete": complete},
            "current_role_refs": [value for value in assignees if value.startswith("agent://")],
            "current_hand_refs": [value for value in assignees if value.startswith("hand://")],
            "exceptions": ([{"kind": "blocked-cards", "count": counts["blocked"],
                             "summary": f"{counts['blocked']} 个执行步骤被阻塞"}] if counts["blocked"] else [])
                + ([{"kind": "graph-truncated", "count": 1, "summary": "执行计数被截断"}] if not complete else []),
        }

    def project_board_summary(self, project: str, *, limit_per_board: int = 200) -> dict:
        self.store.configure()
        boards = self._visible_boards(project)
        rows: list[dict] = []
        for board in boards:
            rows.extend(self.store.list_cards(
                board=board, status=None, limit=max(1, min(int(limit_per_board), 500))
            ))
        return {"project": project, "boards": boards, "count": len(rows), "cards": rows}

    def assignee_counts(self, project: str | None = None) -> dict[str, int]:
        """Consumer-neutral assignment counts over caller-visible active boards."""
        self.store.configure()
        counts: dict[str, int] = {}
        for board in self._visible_boards(str(project or "")):
            for card in self.store.list_cards(board=board, status=None, limit=500):
                assignee = str(card.get("assignee") or "").strip()
                if assignee:
                    counts[assignee] = counts.get(assignee, 0) + 1
        return counts

    def reassign_card(self, card_id: str, assignee: str, board: str) -> dict:
        self._authorize_board(board)
        if assignee and assignee not in self.profiles.role_names():
            raise ValueError(f"assignee is not a declared Team Role: {assignee}")
        self.store.configure()
        return self.store.reassign(card_id, assignee, board=board)

    def card_subgraph(self, card_id: str, board: str, limit: int = 1000) -> dict:
        self._authorize_board(board)
        self.store.configure()
        return self.store.subgraph(card_id, board=board, limit=max(1, min(int(limit), 1000)))

    def commit_plan(
        self,
        workitem_ref: str,
        subtasks: list[dict],
        planner_ref: str | None = None,
        workflow_ref: str | None = None,
    ) -> dict:
        item = self.workitem_api.get_workitem(workitem_ref)
        if item.get("status") != "active":
            raise ValueError("only an active WorkItem can receive a plan")
        project = str(item["project_ref"]).removeprefix("project://")
        self._authorize_project(project)
        runtime = item.get("runtime") or {}
        board = str(runtime.get("board_ref") or "").removeprefix("kanban://")
        root = str(runtime.get("root_card_ref") or "").rsplit("/", 1)[-1]
        if not board or not root or runtime.get("binding_state") != "bound":
            raise ValueError("WorkItem has no bound execution root")
        workflow = str(workflow_ref or "").removeprefix("workflow://").strip() or None
        policy = item.get("execution_policy") or {}
        if workflow is not None and not policy.get("workflow_ref"):
            raise ValueError("workflow_ref requires a Workflow-bound WorkItem")
        rows = normalize_tasks(subtasks, workflow=workflow)
        legal_roles = self.profiles.role_names()
        for index, row in enumerate(rows):
            assignee = str(row.get("assignee") or "").strip()
            if assignee and assignee not in legal_roles:
                raise ValueError(
                    f"subtasks[{index}].assignee is not a declared Team Role: {assignee}"
                )
        self.store.configure()
        root_state = str((self.store.get(root, board=board) or {}).get("status") or "")
        mode = "decompose" if root_state == "triage" else "append"
        result = self.store.write_graph(
            root,
            rows,
            board=board,
            root_assignee=str(policy.get("coordinator_role_ref") or "agent://cto").removeprefix("agent://"),
            mode=mode,
            workflow=workflow,
        )
        if not result.get("ok"):
            return result
        planner = self.workitem_api.record_planner(
            workitem_ref=workitem_ref, planner_ref=planner_ref
        )
        return {
            **result,
            "workitem_ref": workitem_ref,
            "planner": planner,
            "workflow_ref": f"workflow://{workflow}" if workflow else None,
        }

    def set_card_status(self, card_id: str, status: str, *, board: str) -> dict:
        """Execution-owned workflows request a Card state mutation through this owner API."""
        self._authorize_board(board)
        self.store.configure()
        return self.store.set_status(card_id, status, board=board)

    def raw_card(self, project: str, unit: str, card_id: str) -> dict:
        self._authorize_project(project)
        self.store.configure()
        return self.store.raw_card(project, unit, card_id)

    def raw_cards(self, project: str, unit: str, *, include_archive: bool = False) -> list[dict]:
        self._authorize_project(project)
        self.store.configure()
        return self.store.raw_cards(project, unit, include_archive=include_archive)

    def ready_cards(self, project: str, unit: str) -> list[dict]:
        self._authorize_project(project)
        self.store.configure()
        return self.store.ready_cards(project, unit)

    def archive_card(self, project: str, unit: str, card_id: str) -> dict:
        self._authorize_project(project)
        self.store.configure()
        return self.store.archive_card(project, unit, card_id)

    def comments(self, board: str, card_id: str) -> list[dict]:
        self._authorize_board(board)
        self.store.configure()
        return self.store.comments(board, card_id)

    def add_comment(self, board: str, card_id: str, body: str, author: str = "oc") -> dict:
        self._authorize_board(board)
        self.store.configure()
        return self.store.add_comment(board, card_id, body, author)

    def set_sections(self, board: str, card_id: str, sections: dict) -> dict:
        self._authorize_board(board)
        self.store.configure()
        return self.store.set_sections(board, card_id, sections)

    def annotate(self, card_id: str, *, board: str, **values: object) -> bool:
        self._authorize_board(board)
        self.store.configure()
        return self.store.annotate(card_id, **values)

    def board_known(self, board: str) -> bool:
        self._authorize_board(board)
        self.store.configure()
        return self.store.board_known(board)

    def provision_root(self, manifest: dict, persist: Callable[..., dict]) -> dict:
        """Idempotently create the bound WorkItem root, then persist its binding."""
        runtime = manifest.get("runtime") or {}
        if runtime.get("binding_state") == "bound" and runtime.get("root_card_ref"):
            return manifest
        board = str(runtime.get("board_ref") or "").removeprefix("kanban://")
        project, _unit = parse_board(board)
        self._authorize_project(project)
        marker = f"oc-workitem:{manifest['id']}"
        self.store.configure()
        try:
            rows = self.store.find_by_created_by(marker, board=board, include_archived=True)
            if len(rows) > 1:
                raise RuntimeError("multiple Backlog Cards share WorkItem marker")
            card = rows[0] if rows else None
            if card and card.get("status") == "archived":
                raise RuntimeError("existing WorkItem root Card is archived")
            if card is None:
                ensured = self.store.ensure_board(board)
                if not ensured.get("ok"):
                    raise RuntimeError(ensured.get("error") or "Backlog board initialization failed")
                coordinator = str((manifest.get("execution_policy") or {}).get("coordinator_role_ref") or "")
                created = self.store.create_card(
                    manifest["title"], assignee=coordinator.removeprefix("agent://") or None,
                    body=self._root_body(manifest), board=board,
                    created_by=marker, idempotency_key=marker,
                )
                if created.get("error") or not created.get("id"):
                    raise RuntimeError(created.get("error") or "Backlog root Card creation failed")
                card = {"id": created["id"]}
            return persist(
                manifest, binding_state="bound",
                root_card_ref=f"kanban://{board}/{card['id']}", last_error=None,
            )
        except Exception as error:
            persist(
                manifest, binding_state="failed", root_card_ref=None,
                last_error=f"{type(error).__name__}: {str(error)[:440]}",
            )
            raise

    @staticmethod
    def _root_body(manifest: dict) -> str:
        unit = manifest.get("work_unit_ref")
        lines = [f"WorkItem: {manifest['ref']}", f"Objective: {manifest['objective']}",
                 f"Work Unit: {unit}"]
        for label, key in (("Success criteria", "success_criteria"),
                           ("Constraints", "constraints")):
            values = manifest.get(key) or []
            if values:
                lines.append(f"\n{label}:\n" + "\n".join(f"- {value}" for value in values))
        policy = manifest.get("execution_policy") or {}
        for label, key in (("Required roles", "required_role_refs"),
                           ("Allowed roles", "allowed_role_refs"),
                           ("Allowed hands", "allowed_hand_refs")):
            if policy.get(key):
                lines.append(f"{label}: " + ", ".join(policy[key]))
        return "\n".join(lines)

    def _visible_boards(self, project: str) -> list[str]:
        requested = str(project or "").removeprefix("project://")
        boards: list[str] = []
        for item in self.workitem_api.list_workitems(requested or None).get("workitems", []):
            if item.get("status") != "active":
                continue
            board = str((item.get("runtime") or {}).get("board_ref") or "").removeprefix("kanban://")
            if board:
                boards.append(board)
        return boards

    def _authorize_board(self, board: str) -> None:
        project, _unit = parse_board(board)
        self._authorize_project(project)

    def _authorize_project(self, project: str) -> None:
        actor = self.actor()
        if not actor.founder and project not in actor.allowed_projects:
            raise PermissionError("caller is not scoped to this WorkPlan project")


__all__ = ["PlanningActor", "WorkPlanApplication"]
