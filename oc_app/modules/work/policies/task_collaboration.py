"""OC's adjustable Task-to-Task collaboration rules.

This is deliberately a policy module rather than application plumbing.  Work
continues to own the Task/DAG lifecycle and Project Resources hold Markdown bodies;
the functions below only decide which existing facts satisfy OC's current
collaboration contract.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable

from oc_app.modules.team.api.types import ProfileGraphVersion

TASK_COLLABORATION_POLICY = {
    "policy_id": "oc.work.task-collaboration",
    "version": 3,
}

_EXECUTION_REFS = {
    "task": {
        "execution_ref": "work/task-execution",
        "publication_ref": "work/task-execution/task-result",
    },
    "root": {
        "execution_ref": "work/root-task-execution",
        "publication_ref": "work/root-task-execution/root-task-result",
        "project_publication_ref": (
            "work/root-task-execution/root-task-result/project-knowledge"
        ),
    },
}

MANAGED_CONTEXT_DOCUMENTS = frozenset({"spec.md", "brief.md", "inherited.md"})

_ACCEPTANCE_OUTCOME = re.compile(
    r"(?mi)^\s*OC-ACCEPTANCE:\s*(PASS|PARTIAL|BLOCKED)\s*$",
)
_SUBMISSION_OUTCOMES = {
    "succeeded": "PASS",
    "partial": "PARTIAL",
    "blocked": "BLOCKED",
}
_ACCEPTANCE_LABELS = {
    "succeeded": "验收通过结论",
    "partial": "验收部分完成结论",
    "blocked": "验收阻塞结论",
}


def direct_handoff_sources(
    dependencies: Iterable[object], findings: dict[str, dict],
) -> tuple[dict, ...]:
    """Select only non-empty findings from direct predecessors."""

    rows: list[dict] = []
    for value in dependencies:
        task_id = str(value)
        document = findings.get(task_id)
        if not isinstance(document, dict):
            continue
        content = str(document.get("content") or "").strip()
        if not content:
            continue
        rows.append({
            "task_id": task_id,
            "finding_ref": str(document.get("ref") or ""),
            "content": content,
        })
    return tuple(rows)


def task_execution_descriptor(task: dict) -> dict:
    """Select the one canonical execution surface from Task DAG facts."""

    dag = task.get("dag") if isinstance(task, dict) else None
    role = str((dag or {}).get("role") or "")
    selected = _EXECUTION_REFS.get(role)
    if selected is None:
        task_id = str(task.get("id") or "unknown")
        roots = ", ".join(str(value) for value in (dag or {}).get("root_ids") or ())
        detail = f" ({roots})" if roots else ""
        raise RuntimeError(
            f"Task {task_id} has no unique Root execution route{detail}; "
            "repair the Task dependency graph before starting collaboration"
        )
    task_ref = str(task.get("ref") or "")
    context_ref = str(task.get("context_ref") or "")
    descriptor = {
        "schema_version": "oc.task-execution-descriptor/1",
        **TASK_COLLABORATION_POLICY,
        "task_ref": task_ref,
        "task_revision": str(task.get("revision") or ""),
        "context_ref": context_ref,
        "dag_role": role,
        "root_task_id": str((dag or {}).get("root_id") or ""),
        **selected,
    }
    if not task.get("project"):
        # Only a Project's Root Task contributes to Project knowledge.
        descriptor.pop("project_publication_ref", None)
    versions = []
    allocation = task.get("allocation") or {}
    for row in allocation.get("assignments", []):
        if "graph_version" in row:
            versions.append({
                "profile_ref": row["profile_ref"],
                "participation": row["participation"],
                "graph_version": ProfileGraphVersion.from_dict(
                    row["graph_version"],
                ).to_dict(),
            })
    if versions:
        digest = str(task.get("allocation_digest") or "")
        actual_digest = hashlib.sha256(json.dumps(
            allocation, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        if digest != actual_digest:
            raise RuntimeError("managed execution allocation digest is missing or invalid")
        descriptor["schema_version"] = "oc.task-execution-descriptor/2"
        descriptor["allocation_digest"] = digest
        descriptor["profile_versions"] = versions
    return descriptor


def completion_decision(context_view: dict, outcome: str = "succeeded") -> dict:
    """Return a stable, auditable completion decision from Task Context."""

    selected = str(outcome or "").strip().lower()
    if selected not in _SUBMISSION_OUTCOMES:
        raise ValueError("outcome must be succeeded, partial or blocked")

    documents = context_view.get("documents") if isinstance(context_view, dict) else []
    by_name = {
        str(row.get("name") or ""): str(row.get("content") or "").strip()
        for row in documents or () if isinstance(row, dict)
    }
    declarations = [value.upper() for value in _ACCEPTANCE_OUTCOME.findall(
        by_name.get("acceptance.md", ""),
    )]
    declared = declarations[0] if len(declarations) == 1 else None
    expected = _SUBMISSION_OUTCOMES[selected]
    checks = {
        "findings_published": bool(by_name.get("findings.md")),
        "acceptance_concluded": declared == expected,
    }
    missing = [
        label for name, label in (
            ("findings_published", "执行发现"),
            ("acceptance_concluded", _ACCEPTANCE_LABELS[selected]),
        ) if not checks[name]
    ]
    return {
        **TASK_COLLABORATION_POLICY,
        "outcome": selected,
        "declared_acceptance": declared,
        "acceptance_conclusion_count": len(declarations),
        "allowed": not missing,
        "checks": checks,
        "missing": missing,
        "context_ref": str(context_view.get("context_ref") or ""),
    }


__all__ = [
    "MANAGED_CONTEXT_DOCUMENTS",
    "TASK_COLLABORATION_POLICY",
    "completion_decision",
    "direct_handoff_sources",
    "task_execution_descriptor",
]
