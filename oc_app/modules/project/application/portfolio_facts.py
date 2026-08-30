"""On-demand Project portfolio facts assembled from injected public APIs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ProjectQuery(Protocol):
    def list_projects(self) -> dict: ...


class WorkQuery(Protocol):
    def list_tasks(self, project: str, *, include_archived: bool = False,
                   limit: int = 500) -> dict: ...


@dataclass(frozen=True, slots=True)
class ProjectPortfolioFacts:
    """Project-owned operational query; no projection store or UI DTO."""

    projects: ProjectQuery
    work: WorkQuery

    def load(self) -> dict:
        """Read current portfolio facts on demand; no cache or point-in-time guarantee."""
        projects = self.projects.list_projects().get("projects") or []
        states: dict[str, dict] = {}
        details: list[dict] = []
        for project in projects:
            slug = str(project.get("slug") or "")
            if not slug:
                continue
            board_facts = self.work.list_tasks(slug, limit=500)
            board = str(board_facts.get("board") or f"{slug}/_work")
            cards = board_facts.get("tasks") or []
            columns = {
                name: [] for name in ("todo", "ready", "running", "blocked", "done")
            }
            for card in cards:
                status = str(card.get("status") or "")
                if status in columns:
                    columns[status].append(card)
            states[board] = {
                "running": [str(row.get("id") or "") for row in columns["running"]],
                "blocked": [str(row.get("id") or "") for row in columns["blocked"]],
                "ready": [str(row.get("id") or "") for row in columns["ready"]],
                "oldest_blocked_at": None,
                "last_move_at": None,
            }
            details.append({
                "board": board,
                "columns": columns,
                "truncated": {name: bool(board_facts.get("truncated")) for name in columns},
            })
        return {
            "projects": projects,
            "boards": states,
            "boards_detail": details,
            "cost": {},
            "work_pipeline": {"board": None},
        }


__all__ = ["ProjectPortfolioFacts"]
