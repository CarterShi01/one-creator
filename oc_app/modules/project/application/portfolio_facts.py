"""On-demand Project portfolio facts assembled from injected public APIs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ProjectQuery(Protocol):
    def list_projects(self) -> dict: ...


class WorkItemQuery(Protocol):
    def list_workitems(self, project: str | None = None) -> dict: ...


class WorkPlanQuery(Protocol):
    def board_summary(self, board: str, *, limit: int = 500) -> dict: ...


class ExecutionQuery(Protocol):
    def work_changes(self, **query: object) -> dict: ...


@dataclass(frozen=True, slots=True)
class ProjectPortfolioFacts:
    """Project-owned operational query; no projection store or UI DTO."""

    projects: ProjectQuery
    workitems: WorkItemQuery
    plans: WorkPlanQuery
    execution: ExecutionQuery

    def load(self) -> dict:
        """Read current portfolio facts on demand; no cache or point-in-time guarantee."""
        projects = self.projects.list_projects().get("projects") or []
        states: dict[str, dict] = {}
        details: list[dict] = []
        for item in self.workitems.list_workitems().get("workitems") or []:
            board = str(
                (item.get("runtime") or {}).get("board_ref") or ""
            ).removeprefix("kanban://")
            if not board:
                continue
            board_facts = self.plans.board_summary(board, limit=500)
            cards = board_facts.get("cards") or []
            events = self.execution.work_changes(board=board, limit=50).get("events") or []
            columns = {
                name: []
                for name in ("triage", "todo", "ready", "running", "blocked", "done")
            }
            for card in cards:
                status = str(card.get("status") or "")
                if status in columns:
                    columns[status].append(card)
            projected = [
                {"id": int(event.get("id") or 0), "created_at": event.get("created_at")}
                for event in events
            ]
            states[board] = {
                "running": [str(row.get("id") or "") for row in columns["running"]],
                "blocked": [str(row.get("id") or "") for row in columns["blocked"]],
                "ready": [str(row.get("id") or "") for row in columns["ready"]],
                "oldest_blocked_at": None,
                "last_move_at": projected[-1]["created_at"] if projected else None,
            }
            truncated = board_facts.get("truncated") or {}
            details.append({
                "board": board,
                "columns": columns,
                "truncated": {
                    name: bool(truncated.get(name)) for name in columns
                },
            })
        return {
            "projects": projects,
            "boards": states,
            "boards_detail": details,
            "cost": {},
            "work_pipeline": {"board": None},
        }


__all__ = ["ProjectPortfolioFacts"]
