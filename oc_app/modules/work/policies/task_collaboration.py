"""OC's adjustable Task-to-Task collaboration rules.

This is deliberately a policy module rather than application plumbing.  Work
continues to own the Task/DAG lifecycle and Memory owns the Markdown bodies;
the functions below only decide which existing facts satisfy OC's current
collaboration contract.
"""

from __future__ import annotations

import re
from collections.abc import Iterable


TASK_COLLABORATION_POLICY = {
    "policy_id": "oc.work.task-collaboration",
    "version": 1,
}

MANAGED_CONTEXT_DOCUMENTS = frozenset({"spec.md", "brief.md", "inherited.md"})

_ACCEPTANCE_PASS = re.compile(r"(?mi)^\s*OC-ACCEPTANCE:\s*PASS\s*$")


def direct_handoff_sources(
    dependencies: Iterable[object], findings: dict[str, dict],
) -> tuple[dict, ...]:
    """Select only non-empty findings from direct Kanboard predecessors."""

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


def completion_decision(context_view: dict) -> dict:
    """Return a stable, auditable completion decision from Task Context."""

    documents = context_view.get("documents") if isinstance(context_view, dict) else []
    by_name = {
        str(row.get("name") or ""): str(row.get("content") or "").strip()
        for row in documents or () if isinstance(row, dict)
    }
    checks = {
        "findings_published": bool(by_name.get("findings.md")),
        "acceptance_passed": bool(_ACCEPTANCE_PASS.search(by_name.get("acceptance.md", ""))),
    }
    missing = [
        label for name, label in (
            ("findings_published", "执行发现"),
            ("acceptance_passed", "验收通过结论"),
        ) if not checks[name]
    ]
    return {
        **TASK_COLLABORATION_POLICY,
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
]
