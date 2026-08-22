"""WorkItem aggregate local invariants."""

from __future__ import annotations

from pydantic import ValidationError

from oc_app.models.context import ContextConfig
from oc_app.domains.workitem.models import ExecutionPolicy, Labels, RuntimeBinding, WorkItem, compile_tool_policy


def payload() -> dict:
    return {"ref": "workitem://one-creator/wi_ship-release", "id": "wi_ship-release", "project_ref": "project://one-creator",
            "title": "Ship release", "objective": "Ship a release that users can install.", "success_criteria": ["Users install it."],
            "labels": Labels(kind="feature", intent="build", source="founder", impact="medium", urgency="normal", risk="low", horizon="this-week", tags=[]),
            "context": ContextConfig.model_validate({"version": 1, "environment": {"session_policy": "current",
            "memory_scopes": ["project"], "desk_policy": "explicit-refs", "notebook_policy": "explicit-refs",
            "inheritance": ["project", "goals"], "explicit_refs": []}, "sources": [{"id": "work-unit", "kind": "work-unit",
            "ref": "work://one-creator/wi_ship-release-ship-release", "required": True}], "sinks": [], "channels": []}), "execution_policy": ExecutionPolicy(),
            "runtime": RuntimeBinding(board_ref="kanban://one-creator/wi_ship-release-ship-release", binding_state="pending"),
            "created_by_ref": "principal://founder", "created_at": "t", "updated_at": "t", "revision": 1}


def main() -> int:
    item = WorkItem.model_validate(payload())
    assert item.status == "active"
    try:
        WorkItem.model_validate(payload() | {"id": "wi_other"})
    except ValidationError:
        pass
    else:
        raise AssertionError("mismatched WorkItem ref/id was accepted")
    try:
        WorkItem.model_validate(payload() | {"schema_version": 2})
    except ValidationError:
        pass
    else:
        raise AssertionError("unsupported WorkItem schema version was accepted")
    policy = ExecutionPolicy.model_validate({
        "tool_policy": {"version": 1, "filesystem": "read-only", "shell": False, "network": False,
                        "derived_from": {"autonomy": "mode-a", "risk": "high", "intent": "validate", "kind": "quality"}},
    })
    assert policy.tool_policy is not None and policy.tool_policy.filesystem == "read-only"
    try:
        ExecutionPolicy.model_validate({"tool_policy": {"version": 1, "filesystem": "danger-full-access", "shell": True,
                                                           "network": True, "derived_from": {"autonomy": "mode-a", "risk": "low",
                                                                                                 "intent": "build", "kind": "feature"}}})
    except ValidationError:
        pass
    else:
        raise AssertionError("wider-than-contract tool policy was accepted")
    assert compile_tool_policy(payload()["labels"], "mode-a").filesystem == "workspace-write"
    assert compile_tool_policy(payload()["labels"], "mode-b").filesystem == "read-only"
    print("oc_app WorkItem aggregate: local identity and nested invariants pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
