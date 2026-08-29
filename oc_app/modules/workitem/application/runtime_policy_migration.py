"""Deterministic legacy Hand placement to Runtime placement migration.

The mapper is deliberately explicit: a hand ref absent from the operator-owned
mapping is reported and never inferred from a hostname, profile name, or
executor label.  It is pure so dry-runs and rollback exports can be compared
before any WorkItem CAS update.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.execution_policy import ExecutionPolicy


@dataclass(frozen=True, slots=True)
class PlacementTarget:
    executor_kinds: tuple[str, ...]
    runtime_host_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.executor_kinds:
            raise ValueError("each Hand mapping requires at least one executor kind")


@dataclass(frozen=True, slots=True)
class PolicyMigration:
    state: str
    policy: ExecutionPolicy
    unmapped_hand_refs: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()


def _ordered_union(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _targets(refs: list[str], mapping: dict[str, PlacementTarget]) -> tuple[list[str], list[str], list[str]]:
    executors: list[str] = []
    hosts: list[str] = []
    missing: list[str] = []
    for ref in refs:
        target = mapping.get(ref)
        if target is None:
            missing.append(ref)
            continue
        executors.extend(target.executor_kinds)
        hosts.extend(target.runtime_host_refs)
    return _ordered_union(executors), _ordered_union(hosts), missing


def migrate_execution_policy(
    policy: ExecutionPolicy,
    mapping: dict[str, PlacementTarget],
) -> PolicyMigration:
    """Return a new-format policy or a fail-closed migration report."""
    legacy = policy.preferred_hand_refs + policy.allowed_hand_refs
    if not legacy:
        return PolicyMigration(state="already_new", policy=policy)

    preferred_executors, preferred_hosts, missing_preferred = _targets(
        policy.preferred_hand_refs, mapping
    )
    allowed_executors, allowed_hosts, missing_allowed = _targets(
        policy.allowed_hand_refs, mapping
    )
    missing = tuple(_ordered_union(missing_preferred + missing_allowed))
    if missing:
        return PolicyMigration(state="unmapped", policy=policy, unmapped_hand_refs=missing)

    conflicts: list[str] = []
    comparisons = (
        ("preferred_executor_kinds", policy.preferred_executor_kinds, preferred_executors),
        ("allowed_executor_kinds", policy.allowed_executor_kinds, allowed_executors),
        ("preferred_runtime_host_refs", policy.preferred_runtime_host_refs, preferred_hosts),
        ("allowed_runtime_host_refs", policy.allowed_runtime_host_refs, allowed_hosts),
    )
    for field, current, derived in comparisons:
        # Empty legacy allow-lists mean unrestricted; they do not invalidate a
        # new-format allow-list already written by a newer caller.
        if derived and current and current != derived:
            conflicts.append(field)
    if conflicts:
        return PolicyMigration(
            state="conflict", policy=policy, conflicts=tuple(conflicts),
        )

    values = policy.model_dump(mode="json")
    values.update({
        "preferred_hand_refs": [],
        "allowed_hand_refs": [],
        "preferred_executor_kinds": preferred_executors or policy.preferred_executor_kinds,
        "allowed_executor_kinds": allowed_executors or policy.allowed_executor_kinds,
        "preferred_runtime_host_refs": preferred_hosts or policy.preferred_runtime_host_refs,
        "allowed_runtime_host_refs": allowed_hosts or policy.allowed_runtime_host_refs,
    })
    migrated = ExecutionPolicy.model_validate(values)
    return PolicyMigration(state="migratable", policy=migrated)


__all__ = ["PlacementTarget", "PolicyMigration", "migrate_execution_policy"]
