"""WorkItem execution authorization policy declaration."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, model_validator


_ROLE = re.compile(r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
_HAND = re.compile(r"^hand://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
_EXECUTOR = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_RUNTIME_HOST = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~:/-]{0,254}$")
_WORKFLOW = re.compile(r"^workflow://[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
_READ_ONLY_INTENTS = frozenset({"validate", "learn", "decide", "protect"})
_READ_ONLY_KINDS = frozenset({"research", "experiment", "decision", "security", "compliance", "quality", "procurement"})
_NETWORK_INTENTS = frozenset({"learn", "communicate", "grow"})
_NETWORK_KINDS = frozenset({"research", "integration", "content", "procurement"})


class ToolPolicySource(BaseModel):
    """Inputs recorded when the WorkItem authority compiled a tool policy."""

    model_config = ConfigDict(extra="forbid")

    autonomy: str = Field(min_length=1, max_length=32)
    risk: str = Field(min_length=1, max_length=32)
    intent: str = Field(min_length=1, max_length=32)
    kind: str = Field(min_length=1, max_length=32)


class ToolPolicy(BaseModel):
    """Neutral, persisted v1 execution ceiling consumed by Runner adapters.

    It is optional solely for rolling reads of durable WorkItems written before
    the legacy manager began compiling it.  New command use cases must always
    derive and persist one; a caller cannot submit a wider policy directly.
    """

    model_config = ConfigDict(extra="forbid")

    version: int = Field(default=1, frozen=True)
    filesystem: str
    shell: bool
    network: bool
    derived_from: ToolPolicySource

    @model_validator(mode="after")
    def valid_v1_policy(self) -> "ToolPolicy":
        if self.version != 1:
            raise ValueError("unsupported tool policy version")
        if self.filesystem not in {"read-only", "workspace-write"}:
            raise ValueError("invalid tool policy filesystem")
        return self


class ExecutionPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coordinator_role_ref: str | None = None
    required_role_refs: list[str] = Field(default_factory=list, max_length=64)
    allowed_role_refs: list[str] = Field(default_factory=list, max_length=128)
    preferred_hand_refs: list[str] = Field(default_factory=list, max_length=32)
    allowed_hand_refs: list[str] = Field(default_factory=list, max_length=64)
    preferred_executor_kinds: list[str] = Field(default_factory=list, max_length=16)
    allowed_executor_kinds: list[str] = Field(default_factory=list, max_length=32)
    preferred_runtime_host_refs: list[str] = Field(default_factory=list, max_length=32)
    allowed_runtime_host_refs: list[str] = Field(default_factory=list, max_length=64)
    workflow_ref: str | None = None
    tool_policy: ToolPolicy | None = None

    @model_validator(mode="after")
    def coherent_allow_lists(self) -> "ExecutionPolicy":
        for values, pattern, label in ((self.required_role_refs, _ROLE, "role"), (self.allowed_role_refs, _ROLE, "role"),
                                       (self.preferred_hand_refs, _HAND, "hand"), (self.allowed_hand_refs, _HAND, "hand"),
                                       (self.preferred_executor_kinds, _EXECUTOR, "executor"),
                                       (self.allowed_executor_kinds, _EXECUTOR, "executor"),
                                       (self.preferred_runtime_host_refs, _RUNTIME_HOST, "runtime Host"),
                                       (self.allowed_runtime_host_refs, _RUNTIME_HOST, "runtime Host")):
            if len(values) != len(set(values)) or any(not pattern.fullmatch(value) for value in values):
                raise ValueError(f"ExecutionPolicy {label} refs must be unique and valid")
        if self.workflow_ref is not None and not _WORKFLOW.fullmatch(self.workflow_ref):
            raise ValueError("invalid workflow_ref")
        required, allowed = set(self.required_role_refs), set(self.allowed_role_refs)
        if allowed and not required <= allowed:
            raise ValueError("required roles must be allowed")
        if self.coordinator_role_ref is not None:
            if not _ROLE.fullmatch(self.coordinator_role_ref):
                raise ValueError("invalid coordinator role")
            if allowed and self.coordinator_role_ref not in allowed:
                raise ValueError("coordinator role must be allowed")
        preferred_hands, allowed_hands = set(self.preferred_hand_refs), set(self.allowed_hand_refs)
        if allowed_hands and not preferred_hands <= allowed_hands:
            raise ValueError("preferred hands must be allowed")
        preferred_executors, allowed_executors = (
            set(self.preferred_executor_kinds), set(self.allowed_executor_kinds)
        )
        if allowed_executors and not preferred_executors <= allowed_executors:
            raise ValueError("preferred executors must be allowed")
        preferred_hosts, allowed_hosts = (
            set(self.preferred_runtime_host_refs), set(self.allowed_runtime_host_refs)
        )
        if allowed_hosts and not preferred_hosts <= allowed_hosts:
            raise ValueError("preferred runtime Hosts must be allowed")
        return self


def compile_tool_policy(labels: object, autonomy: str | None) -> ToolPolicy:
    """Compile the legacy-neutral v1 ceiling; callers cannot provide it."""

    values = labels.model_dump(mode="json") if hasattr(labels, "model_dump") else labels
    values = values if isinstance(values, dict) else {}
    mode, risk = str(autonomy or "unset"), str(values.get("risk") or "unknown")
    intent, kind = str(values.get("intent") or "unknown"), str(values.get("kind") or "unknown")
    read_only = (mode != "mode-a" or risk not in {"none", "low", "medium"}
                 or intent in _READ_ONLY_INTENTS or kind in _READ_ONLY_KINDS)
    filesystem = "read-only" if read_only else "workspace-write"
    return ToolPolicy(version=1, filesystem=filesystem,
                      shell=filesystem == "workspace-write" and risk in {"none", "low", "medium"},
                      network=intent in _NETWORK_INTENTS or kind in _NETWORK_KINDS,
                      derived_from=ToolPolicySource(autonomy=mode, risk=risk, intent=intent, kind=kind))


__all__ = ["ExecutionPolicy", "ToolPolicy", "ToolPolicySource", "compile_tool_policy"]
