"""DAG invariants and read projections over native Task links."""

from __future__ import annotations

from collections import deque


def _dependencies(task: dict) -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        str(value) for value in task.get("dependencies") or () if value
    ))


def _index(tasks: list[dict]) -> tuple[dict[str, dict], dict[str, set[str]]]:
    by_id = {str(task.get("id")): task for task in tasks}
    downstream: dict[str, set[str]] = {task_id: set() for task_id in by_id}
    for child, task in by_id.items():
        for parent in _dependencies(task):
            if parent in downstream:
                downstream[parent].add(child)
    return by_id, downstream


def _id_order(value: str) -> tuple[int, int | str]:
    return (0, int(value)) if value.isdigit() else (1, value)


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


def dag_membership(tasks: list[dict]) -> dict[str, dict]:
    """Derive every Task's terminal Root(s) from dependency links.

    A Root Task is a native Task with no downstream dependant. A
    healthy planned affair gives every member exactly one reachable Root. A
    legacy or manually edited Task can still fan out to several Roots; that
    ambiguity is exposed instead of being hidden behind ownership metadata.
    """
    by_id, downstream = _index(tasks)
    root_sets: dict[str, set[str]] = {
        task_id: ({task_id} if not children else set())
        for task_id, children in downstream.items()
    }
    outstanding = {task_id: len(children) for task_id, children in downstream.items()}
    queue = deque(task_id for task_id, count in outstanding.items() if count == 0)
    while queue:
        child = queue.popleft()
        for parent in _dependencies(by_id[child]):
            if parent not in by_id:
                continue
            root_sets[parent].update(root_sets[child])
            outstanding[parent] -= 1
            if outstanding[parent] == 0:
                queue.append(parent)

    family_sizes: dict[str, int] = {}

    def family_size(root_id: str) -> int:
        if root_id in family_sizes:
            return family_sizes[root_id]
        visible = {root_id}
        queue = deque((root_id,))
        while queue:
            current = queue.popleft()
            for parent in _dependencies(by_id[current]):
                if parent in by_id and parent not in visible:
                    visible.add(parent)
                    queue.append(parent)
        family_sizes[root_id] = len(visible)
        return len(visible)

    result: dict[str, dict] = {}
    for task_id in by_id:
        root_ids = sorted(root_sets[task_id], key=_id_order)
        root_id = root_ids[0] if len(root_ids) == 1 else None
        result[task_id] = {
            "root_id": root_id,
            "root_ids": root_ids,
            "role": (
                "root" if root_id == task_id
                else "task" if root_id is not None
                else "shared"
            ),
            "size": family_size(root_id) if root_id is not None else None,
        }
    return result


def shared_root_problem(before: list[dict], after: list[dict]) -> str | None:
    """Explain why a change would leave a Task with no unique Root, else ``None``.

    Only Tasks that had one Root before and several after count, so a legacy
    graph that is already ambiguous does not block unrelated edits.
    """
    old, new = dag_membership(before), dag_membership(after)
    broken = sorted(
        (task_id for task_id, row in new.items()
         if row["root_id"] is None and old.get(task_id, {}).get("root_id") is not None),
        key=_id_order,
    )
    if not broken:
        return None
    roots = sorted({root for task_id in broken for root in new[task_id]["root_ids"]}, key=_id_order)
    return (
        "this dependency would make Task " + ", ".join(broken)
        + " feed more than one final Task (" + ", ".join(roots) + "); a Task can belong to"
        " only one affair, so make the later Task depend on that affair's final Task instead"
    )


def annotate_dag_membership(tasks: list[dict]) -> list[dict]:
    if problem := cycle_problem(tasks):
        raise RuntimeError(problem)
    membership = dag_membership(tasks)
    return [{**task, "dag": membership[str(task.get("id"))]} for task in tasks]


def task_family(tasks: list[dict], selected: str) -> tuple[str, list[dict]]:
    """Resolve one selected Task to its unique Root and that Root's ancestors."""
    by_id, _downstream = _index(tasks)
    if selected not in by_id:
        raise KeyError(selected)
    membership = dag_membership(tasks)
    roots = membership[selected]["root_ids"]
    if len(roots) != 1:
        raise RuntimeError(
            f"Task {selected} reaches multiple Root Tasks ({', '.join(roots)}); "
            "open a specific Root Task or repair the fan-out dependency links"
        )
    root_id = roots[0]
    visible = {root_id}
    queue = deque((root_id,))
    while queue:
        current = queue.popleft()
        for parent in _dependencies(by_id[current]):
            if parent in by_id and parent not in visible:
                visible.add(parent)
                queue.append(parent)
    return root_id, [task for task in tasks if str(task.get("id")) in visible]


def graph_projection(tasks: list[dict], *, project: str | None,
                     root_id: str = "", limit: int = 1000) -> dict:
    by_id = {str(task.get("id")): dict(task) for task in tasks}
    bounded = max(1, min(int(limit), 1000))
    ordered = list(by_id)[:bounded]
    truncated = len(by_id) > bounded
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
        "root_id": root_id,
        "cards": nodes,
        "links": links,
        "truncated": truncated,
    }


__all__ = [
    "annotate_dag_membership", "cycle_problem", "dag_membership",
    "graph_projection", "ready_ids", "task_family",
]
