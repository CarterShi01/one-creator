"""DAG invariants and projections over Kanboard Task links."""

from __future__ import annotations

from collections import deque


def _dependencies(task: dict) -> tuple[str, ...]:
    return tuple(dict.fromkeys(str(value) for value in task.get("dependencies") or () if value))


def cycle_problem(tasks: list[dict]) -> str | None:
    by_id = {str(task.get("id")): task for task in tasks}
    color: dict[str, int] = {}

    def visit(task_id: str) -> str | None:
        color[task_id] = 1
        for dependency in _dependencies(by_id[task_id]):
            if dependency == task_id:
                return f"task {task_id} cannot depend on itself"
            if dependency not in by_id:
                continue
            if color.get(dependency) == 1:
                return "task dependencies contain a cycle"
            if color.get(dependency, 0) == 0 and (problem := visit(dependency)):
                return problem
        color[task_id] = 2
        return None

    for task_id in by_id:
        if color.get(task_id, 0) == 0 and (problem := visit(task_id)):
            return problem
    return None


def ready_ids(tasks: list[dict]) -> set[str]:
    by_id = {str(task.get("id")): task for task in tasks}
    done = {task_id for task_id, task in by_id.items() if task.get("status") == "done"}
    return {
        task_id for task_id, task in by_id.items()
        if task.get("status") == "todo"
        and all(dependency in done for dependency in _dependencies(task))
    }


def graph_projection(tasks: list[dict], *, project: str, board: str,
                     selected: str | None = None, limit: int = 1000) -> dict:
    by_id = {str(task.get("id")): dict(task) for task in tasks}
    if selected is not None and selected not in by_id:
        raise KeyError(selected)

    children: dict[str, set[str]] = {task_id: set() for task_id in by_id}
    for child, task in by_id.items():
        for parent in _dependencies(task):
            if parent in by_id:
                children[parent].add(child)

    visible = set(by_id)
    if selected is not None:
        visible = {selected}
        queue = deque([selected])
        while queue:
            current = queue.popleft()
            neighbours = set(_dependencies(by_id[current])) | children[current]
            for neighbour in neighbours:
                if neighbour in by_id and neighbour not in visible:
                    visible.add(neighbour)
                    queue.append(neighbour)

    bounded = max(1, min(int(limit), 1000))
    ordered = [task_id for task_id in by_id if task_id in visible]
    truncated = len(ordered) > bounded
    ordered = ordered[:bounded]
    included = set(ordered)

    depth: dict[str, int] = {task_id: 0 for task_id in included}
    for _ in range(len(included)):
        changed = False
        for child in ordered:
            parents = [parent for parent in _dependencies(by_id[child]) if parent in included]
            value = max((depth[parent] + 1 for parent in parents), default=0)
            if value != depth[child]:
                depth[child] = value
                changed = True
        if not changed:
            break

    nodes = []
    for task_id in ordered:
        task = dict(by_id[task_id])
        task["depth"] = depth[task_id]
        nodes.append(task)
    links = [
        {"parent": parent, "child": child}
        for child in ordered for parent in _dependencies(by_id[child])
        if parent in included
    ]
    return {
        "project": project,
        "board": board,
        "root_id": selected or "",
        "cards": nodes,
        "links": links,
        "truncated": truncated,
    }


__all__ = ["cycle_problem", "graph_projection", "ready_ids"]
