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
    print("oc_app WorkItem execution policy: role authorization invariant pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
