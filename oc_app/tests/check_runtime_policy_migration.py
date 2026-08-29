from oc_app.modules.workitem.application.runtime_policy_migration import (
    PlacementTarget,
    migrate_execution_policy,
)
from oc_app.modules.workitem.domain.execution_policy import ExecutionPolicy


mapping = {
    "hand://claude": PlacementTarget(("claude-code",), ("host_claude",)),
    "hand://codex": PlacementTarget(("codex",), ("host_codex",)),
}
legacy = ExecutionPolicy(
    preferred_hand_refs=["hand://claude"],
    allowed_hand_refs=["hand://claude", "hand://codex"],
)
result = migrate_execution_policy(legacy, mapping)
assert result.state == "migratable"
assert result.policy.preferred_hand_refs == []
assert result.policy.allowed_hand_refs == []
assert result.policy.preferred_executor_kinds == ["claude-code"]
assert result.policy.allowed_executor_kinds == ["claude-code", "codex"]
assert result.policy.allowed_runtime_host_refs == ["host_claude", "host_codex"]

unmapped = migrate_execution_policy(legacy, {"hand://claude": mapping["hand://claude"]})
assert unmapped.state == "unmapped" and unmapped.unmapped_hand_refs == ("hand://codex",)

conflict = legacy.model_copy(update={"preferred_executor_kinds": ["codex"]})
reported = migrate_execution_policy(conflict, mapping)
assert reported.state == "conflict"
assert reported.policy.preferred_hand_refs == ["hand://claude"]

already = migrate_execution_policy(result.policy, mapping)
assert already.state == "already_new"

print("Runtime placement migration: explicit map, conflict, rollback-safe policy checks pass")
