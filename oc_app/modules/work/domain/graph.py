"""Stable affair membership and scoped prerequisites over the one Task model."""

from __future__ import annotations

from collections import deque
from .errors import WorkBoundaryMigrationRequired


def _id_order(value: str) -> tuple[int, int | str]:
    return (0, int(value)) if value.isdigit() else (1, value)


def dependency_edges(task: dict) -> list[dict]:
    edges = task.get("dependency_edges")
    if edges is None:
        return [{"depends_on": str(value), "scope": "task"}
                for value in task.get("dependencies") or ()]
    return [{"depends_on": str(row["depends_on"]), "scope": row["scope"]} for row in edges]


def _index(tasks: list[dict]) -> dict[str, dict]:
    result = {str(task["id"]): task for task in tasks}
    if len(result) != len(tasks):
        raise ValueError("duplicate Task identity")
    return result


def membership_problem(tasks: list[dict]) -> str | None:
    by_id = _index(tasks)
    for identity, task in by_id.items():
        root_id = str(task.get("affair_root_id") or "")
        if not root_id:
            return f"work_boundary_migration_required: Task {identity} has no approved affair boundary"
        root = by_id.get(root_id)
        if root is None or str(root.get("affair_root_id") or "") != root_id:
            return f"Task {identity} must belong to an existing affair Root"
        if task.get("project") != root.get("project"):
            return f"Task {identity} and its affair must have the same Project"
        for edge in dependency_edges(task):
            parent_id, scope = edge["depends_on"], edge["scope"]
            if scope not in {"task", "affair"}:
                return "dependency scope must be task or affair"
            if parent_id == identity:
                return f"Task {identity} cannot depend on itself"
            parent = by_id.get(parent_id)
            if parent is None:
                return f"Task {identity} has an unavailable prerequisite"
            if scope == "affair" and (
                    identity != root_id or str(parent.get("affair_root_id")) != parent_id
                    or parent_id == root_id):
                return "an affair prerequisite must connect two different affair Roots"
    return None


def effective_dependencies(tasks: list[dict]) -> dict[str, tuple[str, ...]]:
    by_id = _index(tasks)
    result = {}
    for identity, task in by_id.items():
        root = by_id.get(str(task.get("affair_root_id"))) or task
        values = [row["depends_on"] for row in dependency_edges(task)]
        if root is not task:
            values.extend(row["depends_on"] for row in dependency_edges(root)
                          if row["scope"] == "affair")
        result[identity] = tuple(dict.fromkeys(values))
    return result


def cycle_problem(tasks: list[dict]) -> str | None:
    by_id = _index(tasks)
    parents = effective_dependencies(tasks)
    members_by_root: dict[str, list[str]] = {}
    for task in tasks:
        identity, root_id = str(task["id"]), str(task.get("affair_root_id"))
        if identity != root_id:
            members_by_root.setdefault(root_id, []).append(identity)
    for identity, task in by_id.items():
        if str(task.get("affair_root_id")) == identity:
            parents[identity] = tuple(dict.fromkeys((*parents[identity], *members_by_root.get(identity, []))))
    children: dict[str, list[str]] = {identity: [] for identity in by_id}
    pending = {}
    for identity, sources in parents.items():
        if identity in sources:
            return f"task {identity} cannot depend on itself"
        selected = [source for source in sources if source in by_id]
        pending[identity] = len(selected)
        for source in selected:
            children[source].append(identity)
    queue = deque(identity for identity, count in pending.items() if count == 0)
    visited = 0
    while queue:
        identity = queue.popleft()
        visited += 1
        for child in children[identity]:
            pending[child] -= 1
            if pending[child] == 0:
                queue.append(child)
    return "task prerequisites contain an effective dependency cycle" if visited != len(by_id) else None


def ready_ids(tasks: list[dict]) -> set[str]:
    done = {str(task["id"]) for task in tasks if task.get("status") == "done"}
    parents = effective_dependencies(tasks)
    unfinished_roots = {
        str(task.get("affair_root_id")) for task in tasks
        if str(task.get("affair_root_id")) != str(task["id"]) and task["status"] != "done"
    }
    return {
        str(task["id"]) for task in tasks
        if task.get("status") == "todo"
        and not task.get("plan_pending")
        and all(parent in done for parent in parents[str(task["id"])])
        and (str(task.get("affair_root_id")) != str(task["id"]) or str(task["id"]) not in unfinished_roots)
    }


def dag_membership(tasks: list[dict]) -> dict[str, dict]:
    problem = membership_problem(tasks)
    if problem:
        if problem.startswith("work_boundary_migration_required"):
            raise WorkBoundaryMigrationRequired()
        raise RuntimeError(problem)
    counts: dict[str, int] = {}
    for task in tasks:
        root = str(task["affair_root_id"])
        counts[root] = counts.get(root, 0) + 1
    return {
        str(task["id"]): {
            "root_id": str(task["affair_root_id"]),
            "root_ids": [str(task["affair_root_id"])],
            "role": "root" if str(task["id"]) == str(task["affair_root_id"]) else "task",
            "size": counts[str(task["affair_root_id"])],
        }
        for task in tasks
    }


def affair_summary(tasks: list[dict], root_id: str) -> dict:
    members = [task for task in tasks if str(task["affair_root_id"]) == root_id]
    root = next(task for task in members if str(task["id"]) == root_id)
    counts = {name: sum(task.get("status") == name for task in members)
              for name in ("done", "running", "blocked", "ready")}
    if root["status"] == "done" and counts["done"] != len(members):
        raise RuntimeError("affair_integrity_error: completed Root has unfinished members")
    state = (
        root["status"] if root["status"] in {"done", "archived"}
        else "blocked" if root.get("affair_control")
        else "blocked" if counts["blocked"]
        else "running" if counts["running"]
        else "ready" if counts["ready"]
        else "todo"
    )
    return {
        "state": state, "members_total": len(members), "members_done": counts["done"],
        "running": counts["running"], "blocked": counts["blocked"], "ready": counts["ready"],
        "integration_pending": root["status"] not in {"done", "archived"} and len(members) > 1,
        "control": root.get("affair_control"),
    }


def annotate_dag_membership(tasks: list[dict]) -> list[dict]:
    if problem := cycle_problem(tasks):
        raise RuntimeError(problem)
    membership = dag_membership(tasks)
    prerequisites = effective_dependencies(tasks)
    grouped: dict[str, list[dict]] = {}
    for task in tasks:
        grouped.setdefault(str(task["affair_root_id"]), []).append(task)
    summaries = {identity: affair_summary(grouped[identity], identity) for identity, row in membership.items()
                 if row["role"] == "root"}
    return [
        {**task, "affair_ref": f"work://task/{task['affair_root_id']}",
         "dag": membership[str(task["id"])],
         "effective_dependencies": list(prerequisites[str(task["id"])]),
         **({"affair_summary": summaries[str(task["id"])]}
            if membership[str(task["id"])]["role"] == "root" else {})}
        for task in tasks
    ]


def shared_root_problem(before: list[dict], after: list[dict]) -> str | None:
    """Compatibility name for callers; prerequisites never change membership."""
    return membership_problem(after) or cycle_problem(after)


def task_family(tasks: list[dict], selected: str) -> tuple[str, list[dict]]:
    membership = dag_membership(tasks)
    if selected not in membership:
        raise KeyError(selected)
    root = membership[selected]["root_id"]
    return root, [task for task in tasks if str(task["affair_root_id"]) == root]


def graph_projection(tasks: list[dict], *, project: str | None,
                     root_id: str = "", limit: int = 1000) -> dict:
    by_id = _index(tasks)
    ordered = list(by_id)[:max(1, min(int(limit), 1000))]
    included = set(ordered)
    parents = effective_dependencies(tasks)
    depth = {identity: 0 for identity in included}
    queue = deque(ordered)
    for _ in range(len(ordered)):
        changed = False
        for child in list(queue):
            value = max((depth[parent] + 1 for parent in parents[child] if parent in included), default=0)
            if value != depth[child]:
                depth[child] = value
                changed = True
        if not changed:
            break
    links = []
    for child in ordered:
        direct = {row["depends_on"]: row["scope"] for row in dependency_edges(by_id[child])}
        links.extend(
            {"parent": parent, "child": child, "scope": direct.get(parent, "affair"),
             "derived": parent not in direct}
            for parent in parents[child] if parent in included
        )
    return {
        "project": project, "root_id": root_id,
        "cards": [{**by_id[identity], "depth": depth[identity]} for identity in ordered],
        "links": links, "truncated": len(tasks) > len(ordered),
    }


__all__ = [
    "annotate_dag_membership", "cycle_problem", "dag_membership", "graph_projection",
    "ready_ids", "task_family", "membership_problem", "effective_dependencies",
    "dependency_edges", "affair_summary", "shared_root_problem",
]
