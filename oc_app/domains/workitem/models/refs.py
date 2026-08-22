"""Stable WorkItem logical addressing; no storage or execution dependencies."""

from __future__ import annotations

import re
import uuid

from oc_app.models.context import ContextConfig


_SLUG = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
_ID = r"wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?"
_REF = re.compile(rf"^workitem://(?P<project>{_SLUG})/(?P<identifier>{_ID})$")


def parse_workitem_ref(ref: str) -> tuple[str, str]:
    match = _REF.fullmatch(ref)
    if not match:
        raise ValueError(f"invalid WorkItem ref: {ref!r}")
    return match.group("project"), match.group("identifier")


def make_workitem_ref(project: str, identifier: str) -> str:
    ref = f"workitem://{project.removeprefix('project://')}/{identifier}"
    parse_workitem_ref(ref)
    return ref


def derive_workitem_id(created_by_ref: str, request_id: str | None) -> str:
    """Derive the stable create identity used by WorkItem idempotency."""
    seed = f"{created_by_ref}\0{request_id or uuid.uuid4()}"
    return f"wi_{uuid.uuid5(uuid.NAMESPACE_URL, seed).hex}"


def work_unit_ref(context: ContextConfig | dict) -> str:
    """Return the one required Work Unit ref or reject an invalid context."""
    config = ContextConfig.model_validate(context)
    values = [binding.ref for binding in config.sources
              if binding.id == "work-unit" and binding.kind == "work-unit"
              and binding.required and not binding.disabled]
    if len(values) != 1 or values[0] is None:
        raise ValueError("WorkItem context has no unique Work Unit")
    return values[0]


def default_workitem_context(unit_ref: str) -> dict:
    """Canonical persisted ContextConfig for a WorkItem Work Unit."""
    return ContextConfig.model_validate({
        "version": 1,
        "environment": {"session_policy": "current", "memory_scopes": ["project"],
                        "desk_policy": "explicit-refs", "notebook_policy": "explicit-refs",
                        "inheritance": ["project", "goals"], "explicit_refs": []},
        "sources": [{"id": "work-unit", "kind": "work-unit", "ref": unit_ref, "required": True}],
        "sinks": [], "channels": [],
    }).model_dump(mode="json")


def board_ref_for_work_unit(unit_ref: str) -> str | None:
    """Map one valid two-segment Work Unit ref onto its Backlog board."""
    text = str(unit_ref or "")
    if not text.startswith("work://"):
        return None
    parts = text.removeprefix("work://").split("/", 1)
    if len(parts) != 2 or not all(parts) or "/" in parts[1]:
        return None
    return f"kanban://{parts[0]}/{parts[1]}"


def artifact_index_ref_for_work_unit(unit_ref: str) -> str:
    if board_ref_for_work_unit(unit_ref) is None:
        raise ValueError(f"invalid Work Unit ref: {unit_ref}")
    return f"{unit_ref}/artifact-index.yaml"


__all__ = ["artifact_index_ref_for_work_unit", "board_ref_for_work_unit", "default_workitem_context",
           "derive_workitem_id", "make_workitem_ref", "parse_workitem_ref", "work_unit_ref"]
