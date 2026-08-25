"""One policy vocabulary shared by MCP, REST, machine, and worker hosts."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Iterable, Mapping

from .context import InvocationContext


class ApprovalMode(str, Enum):
    NONE = "none"
    CAPABILITY_POLICY = "capability-policy"
    PRIVILEGED = "privileged"


class AuditMode(str, Enum):
    NONE = "none"
    ACCESS = "access"
    OUTCOME = "outcome"


@dataclass(frozen=True, slots=True)
class CapabilityPolicy:
    ref: str
    read_only: bool
    requires_principal: bool = True
    approval: ApprovalMode = ApprovalMode.NONE
    audit: AuditMode = AuditMode.ACCESS
    requires_idempotency: bool = False

    def __post_init__(self) -> None:
        if not self.ref.strip() or "/" not in self.ref:
            raise ValueError("capability policy needs a complete Tool ref")
        if self.read_only and self.requires_idempotency:
            raise ValueError("read-only capabilities cannot require idempotency")

    def authorize(self, context: InvocationContext | None) -> bool:
        return context is not None or not self.requires_principal


class CapabilityPolicyRegistry:
    def __init__(self, policies: Iterable[CapabilityPolicy]) -> None:
        values: dict[str, CapabilityPolicy] = {}
        for policy in policies:
            if policy.ref in values:
                raise ValueError(f"duplicate capability policy: {policy.ref}")
            values[policy.ref] = policy
        self._policies: Mapping[str, CapabilityPolicy] = MappingProxyType(values)

    @classmethod
    def from_tool_inventory(
        cls,
        tools: Mapping[str, bool],
        *,
        anonymous: Iterable[str] = (),
        privileged: Iterable[str] = (),
        sensitive_queries: Iterable[str] = (),
    ) -> "CapabilityPolicyRegistry":
        anonymous_refs = frozenset(anonymous)
        privileged_refs = frozenset(privileged)
        sensitive_refs = frozenset(sensitive_queries)
        unknown = (anonymous_refs | privileged_refs | sensitive_refs) - tools.keys()
        if unknown:
            raise ValueError(f"policy exceptions refer to unknown Tools: {sorted(unknown)}")
        policies = []
        for ref, read_only in sorted(tools.items()):
            policies.append(
                CapabilityPolicy(
                    ref=ref,
                    read_only=read_only,
                    requires_principal=ref not in anonymous_refs,
                    approval=(
                        ApprovalMode.PRIVILEGED
                        if ref in privileged_refs
                        else ApprovalMode.NONE if read_only else ApprovalMode.CAPABILITY_POLICY
                    ),
                    audit=(
                        AuditMode.ACCESS
                        if read_only and ref in sensitive_refs
                        else AuditMode.NONE if read_only else AuditMode.OUTCOME
                    ),
                    requires_idempotency=not read_only,
                )
            )
        return cls(policies)

    def resolve(self, ref: str) -> CapabilityPolicy:
        try:
            return self._policies[ref]
        except KeyError as error:
            raise KeyError(f"no invocation policy for Tool {ref!r}") from error

    def assert_complete(self, refs: Iterable[str]) -> None:
        expected = set(refs)
        actual = set(self._policies)
        if expected != actual:
            raise ValueError(
                f"policy coverage mismatch: missing={sorted(expected - actual)}, "
                f"stale={sorted(actual - expected)}"
            )

    @property
    def policies(self) -> Mapping[str, CapabilityPolicy]:
        return self._policies


__all__ = [
    "ApprovalMode",
    "AuditMode",
    "CapabilityPolicy",
    "CapabilityPolicyRegistry",
]
