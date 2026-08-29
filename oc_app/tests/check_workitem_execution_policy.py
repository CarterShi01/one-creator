"""WorkItem execution policy authorization invariant."""

from __future__ import annotations

from pydantic import ValidationError

from oc_app.modules.workitem.domain import ExecutionPolicy


def main() -> int:
    policy = ExecutionPolicy(required_role_refs=["agent://cto"], allowed_role_refs=["agent://cto", "agent://builder"], coordinator_role_ref="agent://cto")
    assert policy.coordinator_role_ref == "agent://cto"
    try:
        ExecutionPolicy(required_role_refs=["agent://cto"], allowed_role_refs=["agent://builder"])
    except ValidationError:
        pass
    else:
        raise AssertionError("required role outside allow-list was accepted")
    try:
        ExecutionPolicy(preferred_hand_refs=["hand://runner-a"], allowed_hand_refs=["hand://runner-b"])
    except ValidationError:
        pass
    else:
        raise AssertionError("preferred Hand outside allow-list was accepted")
    runtime = ExecutionPolicy(
        preferred_executor_kinds=["codex"],
        allowed_executor_kinds=["codex", "claude-code"],
        preferred_runtime_host_refs=["host_core"],
        allowed_runtime_host_refs=["host_core", "host_spare"],
    )
    assert runtime.preferred_executor_kinds == ["codex"]
    try:
        ExecutionPolicy(
            preferred_runtime_host_refs=["host_other"],
            allowed_runtime_host_refs=["host_core"],
        )
    except ValidationError:
        pass
    else:
        raise AssertionError("preferred Runtime Host outside allow-list was accepted")
    print("oc_app WorkItem execution policy: role authorization invariant pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
