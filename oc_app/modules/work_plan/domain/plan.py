"""Pure WorkPlan addressing and DAG invariants."""

from __future__ import annotations

from typing import Any


def parse_board(board: object) -> tuple[str, str]:
    project, separator, unit = str(board or "").partition("/")
    if not separator or not project or not unit:
        raise ValueError("board must be '<project>/<workitem-unit>'")
    return project, unit


def normalize_tasks(tasks: list[dict[str, Any]], *, workflow: str | None = None) -> list[dict[str, Any]]:
    rows = list(tasks or ())
    if not rows:
        raise ValueError("subtasks must not be empty")
    normalized: list[dict[str, Any]] = []
    step_keys: set[str] = set()
    for index, raw in enumerate(rows):
        if not isinstance(raw, dict):
            raise ValueError(f"subtasks[{index}] must be an object")
        title = str(raw.get("title") or "").strip()
        if not title:
            raise ValueError(f"subtasks[{index}].title must not be empty")
        dependencies = list(raw.get("depends_on", raw.get("parents")) or ())
        if len(dependencies) != len(set(dependencies)) or any(
            isinstance(parent, bool)
            or not isinstance(parent, int)
            or parent < 0
            or parent >= len(rows)
            for parent in dependencies
        ):
            raise ValueError(f"subtasks[{index}] has invalid dependency indexes")
        step_key = str(raw.get("step_key") or "").strip()
        if workflow and not step_key:
            raise ValueError(f"subtasks[{index}].step_key is required by workflow")
        if step_key and step_key in step_keys:
            raise ValueError(f"duplicate workflow step_key: {step_key}")
        if step_key:
            step_keys.add(step_key)
        normalized.append({**raw, "title": title, "depends_on": dependencies})
    problem = cycle_problem(normalized)
    if problem:
        raise ValueError(problem)
    return normalized


def cycle_problem(rows: list[dict[str, Any]]) -> str | None:
    color = [0] * len(rows)

    def visit(node: int) -> str | None:
        color[node] = 1
        for parent in rows[node].get("depends_on") or ():
            if parent == node:
                return f"graph contains a self dependency at index {node}"
            if color[parent] == 1:
                return "graph dependencies contain a cycle"
            if color[parent] == 0 and (problem := visit(parent)):
                return problem
        color[node] = 2
        return None

    for index in range(len(rows)):
        if color[index] == 0 and (problem := visit(index)):
            return problem
    return None


__all__ = ["cycle_problem", "normalize_tasks", "parse_board"]
