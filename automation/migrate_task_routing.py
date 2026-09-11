"""Rewrite legacy automatic Task routing to the Profile-derived Hand snapshot."""

from __future__ import annotations

import argparse
import json

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.work.adapters import KanboardWorkStore
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.bootstrap.storage import storage_runtime

from .runtime import _team


def _application() -> WorkApplication:
    principal = "automation://task-routing-migration"
    projects = ObjectDbProjectRepository(factory=storage_runtime().relational)
    return WorkApplication(
        KanboardWorkStore(), actor=lambda: WorkActor(principal, founder=True),
        project_lookup=projects.project, team=_team(principal),
    )


def report(projects: list[str], *, default_assignee: str | None = None,
           apply: bool = False,
           work: object | None = None) -> dict:
    app = work or _application()
    rows: list[dict] = []
    problems: list[dict] = []
    updates = 0
    for project in dict.fromkeys(str(value).strip() for value in projects if str(value).strip()):
        tasks = app.list_tasks(project, include_archived=True, limit=1000)["tasks"]
        for task in tasks:
            execution = task.get("execution") if isinstance(task.get("execution"), dict) else {}
            if execution.get("mode") != "automatic":
                continue
            missing_hand = not str(execution.get("hand") or "").strip()
            if not missing_hand:
                continue
            assignee = str(task.get("assignee") or default_assignee or "").strip()
            if not assignee:
                problems.append({"project": project, "task_id": str(task["id"]),
                                 "reason": "automatic Task has no Team Profile assignee"})
                continue
            candidate = {
                "project": project, "task_id": str(task["id"]),
                "assignee": assignee, "old_execution": execution,
            }
            candidate["expected_revision"] = str(task["revision"])
            rows.append(candidate)
    if apply and problems:
        raise RuntimeError(
            "some automatic Tasks cannot be migrated; assign a Team Profile and retry"
        )
    if apply:
        for candidate in rows:
            updated = app.update_task(
                candidate["project"], candidate["task_id"],
                assignee=candidate["assignee"], execution_mode="automatic",
                expected_revision=candidate["expected_revision"],
            )["task"]
            candidate["new_execution"] = updated.get("execution")
            updates += 1
    return {
        "schema_version": "oc.task-routing-migration/1",
        "mode": "apply" if apply else "dry-run", "candidates": rows,
        "problems": problems, "updates": updates,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", action="append", required=True)
    parser.add_argument("--default-assignee", default=None,
                        help="explicit Team Profile for legacy automatic Tasks without assignee")
    parser.add_argument("--apply", action="store_true")
    arguments = parser.parse_args(argv)
    print(json.dumps(report(arguments.project, default_assignee=arguments.default_assignee,
                            apply=arguments.apply),
                     ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main", "report"]
