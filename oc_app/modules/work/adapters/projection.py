"""The one Task document shape every Work persistence adapter returns.

The projected Task (status vocabulary, allocation fallback, execution flags,
references) is defined once here, apart from where its rows are stored.
"""

from __future__ import annotations

import json
from typing import Any

from oc_app.kernel.references import task_context_ref

STATUSES = ("todo", "running", "blocked", "done")
#: Task metadata keys OC owns; anything else is never written.
META_KEYS = (
    "oc_assignee", "oc_execution_mode", "oc_hand",
    "oc_hand_ref",
    "oc_host_selector", "oc_lane_ref", "oc_idempotency_key",
    "oc_materials_committed", "oc_allocation_json", "oc_allocation_digest",
    "oc_plan_receipt_ref", "oc_dispatchable",
    # OC Autopilot (ADR 0155): an automatic Task run unattended, optionally on
    # one machine and with one Agent kind.
    "oc_unattended", "oc_machine", "oc_agent",
)


def board_for(project: str) -> str:
    return f"{project}/_work"


def task_ref(project: str, task_id: str) -> str:
    # The reference format is a persisted identity (leases, Messages,
    # receipts); it is independent of the storage engine.
    return f"kanban://{board_for(project)}/{task_id}"


def owned_metadata(metadata: dict) -> dict[str, str]:
    return {key: str(value) for key, value in metadata.items() if key in META_KEYS}


def _allocation(task_id: str, metadata: dict) -> dict:
    if metadata.get("oc_allocation_json"):
        try:
            value = json.loads(metadata["oc_allocation_json"])
        except (TypeError, ValueError, json.JSONDecodeError):
            raise ValueError(f"Task {task_id} has invalid allocation metadata")
        if not isinstance(value, dict):
            raise ValueError(f"Task {task_id} has invalid allocation metadata")
        return value
    assignee = metadata.get("oc_assignee") or None
    return {
        "state": "assigned" if assignee else "unresolved",
        "assignments": ([{
            "profile_ref": f"team/{assignee}",
            "responsibility": "Legacy Task owner",
            "participation": "lead",
        }] if assignee else []),
        "alternatives": [],
        "rationale": "Projected from legacy Task assignment metadata.",
        "capability_gaps": ([] if assignee else ["Legacy Task has no explicit allocation."]),
    }


def task_document(
    *,
    project: str,
    task_id: str,
    title: str,
    description: str,
    status: str,
    metadata: dict,
    dependencies: list[str],
    revision: str,
) -> dict[str, Any]:
    """Project one stored Task; *status* is a member of STATUSES or ``archived``."""
    allocation = _allocation(task_id, metadata)
    mode = metadata.get("oc_execution_mode") or "manual"
    return {
        "id": task_id,
        "ref": task_ref(project, task_id),
        "context_ref": task_context_ref(project, task_id),
        "project": project,
        "board": board_for(project),
        "title": title,
        "description": description,
        "status": status,
        "assignee": metadata.get("oc_assignee") or None,
        "allocation": allocation,
        "allocation_digest": metadata.get("oc_allocation_digest") or None,
        "plan_receipt_ref": metadata.get("oc_plan_receipt_ref") or None,
        "idempotency_key": metadata.get("oc_idempotency_key") or None,
        "dependencies": dependencies,
        "execution": {
            "mode": mode,
            "hand": metadata.get("oc_hand") or None,
            "materials_committed": (
                mode != "automatic" or metadata.get("oc_materials_committed") == "1"
            ),
            "dispatchable": (
                metadata.get("oc_dispatchable") == "1"
                if "oc_dispatchable" in metadata
                else bool(metadata.get("oc_assignee") or metadata.get("oc_hand"))
            ),
            "requires_default_execution": (
                mode == "automatic" and allocation.get("state") == "no_team_required"
            ),
            "unattended": mode == "automatic" and metadata.get("oc_unattended") == "1",
            "machine": (
                (metadata.get("oc_machine") or None)
                if mode == "automatic" and metadata.get("oc_unattended") == "1" else None
            ),
            "agent": (
                (metadata.get("oc_agent") or None)
                if mode == "automatic" and metadata.get("oc_unattended") == "1" else None
            ),
        },
        "revision": revision,
    }


__all__ = ["META_KEYS", "STATUSES", "board_for", "owned_metadata", "task_document", "task_ref"]
