"""Task business fields only; no leases, heartbeats, comments or runtime bodies."""

import hashlib

_VERSION_FIELDS = {
    "graph_id", "node_id", "revision", "definition_digest", "manifest_digest",
    "generation_uuid", "skill_node_ids", "reference", "profile_digest",
}


def _assignment(row):
    version = row.get("graph_version")
    return {
        "profile_ref": str(row.get("profile_ref") or ""),
        "participation": str(row.get("participation") or ""),
        "responsibility": str(row.get("responsibility") or ""),
        "graph_version": {key: value for key, value in version.items() if key in _VERSION_FIELDS}
        if isinstance(version, dict) else None,
    }


def task_projection(task: dict | None) -> dict | None:
    if task is None:
        return None
    execution = task.get("execution") or {}
    allocation = task.get("allocation") or {}
    description = str(task.get("description") or "").encode("utf-8")
    return {
        "id": str(task["id"]), "project": task.get("project"),
        "title": str(task.get("title") or ""),
        "description": {"digest": "sha256:" + hashlib.sha256(description).hexdigest(),
                        "bytes": len(description)},
        "status": str(task.get("status") or ""),
        "dependencies": sorted(str(value) for value in task.get("dependencies") or []),
        "context_bindings": task.get("context_bindings") or [],
        "affair_root_id": task.get("affair_root_id"),
        "dependency_edges": task.get("dependency_edges") or [],
        "plan_pending": task.get("plan_pending"),
        "affair_control": task.get("affair_control"),
        "execution_mode": str(execution.get("mode") or "manual"),
        "allocation": {
            "state": str(allocation.get("state") or ""),
            "assignments": sorted(
                (_assignment(row) for row in allocation.get("assignments") or []),
                key=lambda row: (row["profile_ref"], row["participation"]),
            ),
        },
    }


__all__ = ["task_projection"]
