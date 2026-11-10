"""Read-only Project portfolio summary built from Project and Work APIs."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Protocol


class ProjectQuery(Protocol):
    def list_projects(self) -> dict: ...


class WorkQuery(Protocol):
    def list_tasks(self, project: str, *, include_archived: bool = False,
                   limit: int = 500) -> dict: ...


@dataclass(frozen=True, slots=True)
class ProjectPortfolioApplication:
    """Summarise current Project/Work state without inventing attention metrics."""

    projects: ProjectQuery
    work: WorkQuery

    def snapshot(self, *, project: str | None = None,
                 project_type: str | None = None,
                 tag: str | None = None) -> dict:
        rows = self.projects.list_projects().get("projects") or []
        if project is not None:
            rows = [row for row in rows if row.get("slug") == project]
            if not rows:
                raise ValueError(f"unknown project: {project}")
        if tag is not None:
            rows = [row for row in rows if tag in (row.get("tags") or [])]
        if project_type is not None:
            rows = [row for row in rows if project_type in (row.get("types") or [])]

        summaries = []
        totals: Counter[str] = Counter()
        for row in rows:
            slug = str(row.get("slug") or "")
            if not slug:
                continue
            tasks = self.work.list_tasks(project=slug, limit=500)
            counts = Counter(str(task.get("status") or "unknown")
                             for task in (tasks.get("tasks") or []))
            totals.update(counts)
            summaries.append({
                "slug": slug,
                "title": row.get("title"),
                "parent": row.get("parent"),
                "types": list(row.get("types") or []),
                "tags": list(row.get("tags") or []),
                "status": row.get("status"),
                "work": dict(sorted(counts.items())),
                "work_truncated": bool(tasks.get("truncated")),
            })
        return {
            "schema_version": 2,
            "filters": {"project": project, "type": project_type, "tag": tag},
            "projects": summaries,
            "summary": {
                "projects": len(summaries),
                "work": dict(sorted(totals.items())),
            },
        }


__all__ = ["ProjectPortfolioApplication"]
