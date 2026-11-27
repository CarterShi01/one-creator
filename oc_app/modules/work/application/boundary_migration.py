"""Explicit offline preview/apply for legacy Task affair boundaries."""

from __future__ import annotations

import hashlib
import json
from collections import deque

from ..domain.graph import cycle_problem, dependency_edges, membership_problem


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def snapshot_digest(tasks: list[dict]) -> str:
    return digest(sorted(tasks, key=lambda row: int(row["id"])))


def preview_boundaries(tasks: list[dict]) -> dict:
    """Recommend only unambiguous historical sinks; never run on a read path."""
    by_id = {str(task["id"]): task for task in tasks}
    downstream: dict[str, set[str]] = {identity: set() for identity in by_id}
    problems = []
    for identity, task in by_id.items():
        for edge in dependency_edges(task):
            parent = edge["depends_on"]
            if parent not in downstream:
                problems.append({"task_id": identity, "reason": "missing_prerequisite"})
            else:
                downstream[parent].add(identity)
    roots = {identity: ({identity} if not children else set()) for identity, children in downstream.items()}
    pending = {identity: len(children) for identity, children in downstream.items()}
    queue = deque(identity for identity, count in pending.items() if count == 0)
    while queue:
        child = queue.popleft()
        for edge in dependency_edges(by_id[child]):
            parent = edge["depends_on"]
            if parent not in roots:
                continue
            roots[parent].update(roots[child])
            pending[parent] -= 1
            if pending[parent] == 0:
                queue.append(parent)
    mappings = {}
    for identity, task in by_id.items():
        if task.get("affair_root_id") is not None:
            mappings[identity] = str(task["affair_root_id"])
            continue
        if pending[identity]:
            problems.append({"task_id": identity, "reason": "legacy_dependency_cycle"})
            continue
        candidates = roots[identity]
        if len(candidates) != 1:
            problems.append({"task_id": identity, "reason": "ambiguous_roots", "candidates": sorted(candidates)})
            continue
        root = next(iter(candidates))
        if (by_id[root].get("project") != task.get("project")
                or (task["status"] != "archived" and by_id[root]["status"] == "archived")):
            problems.append({"task_id": identity, "reason": "scope_or_archive_boundary", "candidate": root})
            continue
        mappings[identity] = root
    result = {
        "schema": "oc.work-boundary-migration/1", "source_digest": snapshot_digest(tasks),
        "tasks": len(tasks), "mappings": mappings, "problems": problems,
    }
    return {**result, "digest": digest(result)}


def validate_boundary_manifest(manifest: dict, tasks: list[dict], expected_digest: str) -> list[dict]:
    unsigned = {key: value for key, value in manifest.items() if key != "digest"}
    if (manifest.get("schema") != "oc.work-boundary-migration/1"
            or digest(unsigned) != expected_digest or manifest.get("digest") != expected_digest):
        raise ValueError("migration manifest digest does not match the reviewed manifest")
    if manifest.get("source_digest") != snapshot_digest(tasks):
        raise ValueError("migration source changed; preview again")
    mapping = manifest.get("mappings")
    if not isinstance(mapping, dict) or set(mapping) != {str(row["id"]) for row in tasks}:
        raise ValueError("every Task requires one explicit approved mapping")
    converted = [{**task, "affair_root_id": str(mapping[str(task["id"])])} for task in tasks]
    for old, new in zip(tasks, converted):
        if old.get("affair_root_id") is not None and old["affair_root_id"] != new["affair_root_id"]:
            raise ValueError("migration cannot change an already committed affair boundary")
    problem = membership_problem(converted) or cycle_problem(converted)
    if problem:
        raise ValueError(problem)
    return converted


__all__ = ["preview_boundaries", "validate_boundary_manifest", "snapshot_digest"]
