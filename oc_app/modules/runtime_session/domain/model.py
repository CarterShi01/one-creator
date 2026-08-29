"""Sanitized, provider-neutral runtime inventory values."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Availability = Literal["available", "unavailable", "unauthorized", "disabled", "unknown"]
_PROVIDER_REF_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$"


class _JsonValue:
    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class RuntimeCapabilities(_JsonValue):
    provider: str
    availability: Availability
    observed_at: str
    inventory: tuple[str, ...] = ()
    control: tuple[str, ...] = ()
    stream: tuple[str, ...] = ()
    upstream_version: str | None = None
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class RuntimeHostView(_JsonValue):
    provider: str
    ref: str
    name: str | None
    status: str
    online: bool | None
    sandbox_provider: str | None
    configured_harnesses: tuple[str, ...]
    observed_at: str
    availability: Availability = "available"
    # Upstream reports a sanitized readiness enum per accepted Harness
    # spelling. This is live Provider truth, never persisted in OC.
    harness_readiness: dict[str, bool | str] | None = None


@dataclass(frozen=True, slots=True)
class RuntimeHarnessView(_JsonValue):
    provider: str
    ref: str
    label: str | None
    host_ref: str | None
    integration_mode: str | None
    elicitation: str | None
    resume: str | None
    auth: str | None
    interrupt: bool | None
    subagents: bool | None
    observed_at: str
    availability: Availability = "available"


@dataclass(frozen=True, slots=True)
class RuntimeSessionView(_JsonValue):
    provider: str
    ref: str
    title: str | None
    status: str
    agent_ref: str | None
    agent_name: str | None
    harness: str | None
    host_ref: str | None
    runner_ref: str | None
    runner_online: bool | None
    host_online: bool | None
    archived: bool
    parent_ref: str | None
    root_ref: str | None
    provider_project_ref: str | None
    pending_elicitations: int
    created_at: int | None
    updated_at: int | None
    observed_at: str
    availability: Availability = "available"


@dataclass(frozen=True, slots=True)
class RuntimeSessionUsageView(_JsonValue):
    """Sanitized live usage; Omnigent remains the only persistence authority."""

    provider: str
    session_ref: str
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    cache_read_input_tokens: int | None
    cache_creation_input_tokens: int | None
    total_cost_usd: float | None
    reported_models: int
    observed_at: str
    availability: Availability = "available"


@dataclass(frozen=True, slots=True)
class RuntimeCreatedSession:
    """Immutable receipt for one newly bound session-scoped Agent."""

    session: RuntimeSessionView
    agent_ref: str
    agent_version: int
    agent_bundle_sha256: str


@dataclass(frozen=True, slots=True)
class RuntimeSessionQuery:
    limit: int = 100
    cursor: str | None = None
    include_archived: bool = False
    kind: Literal["default", "sub_agent", "any"] = "any"
    provider_project_ref: str | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.limit <= 200:
            raise ValueError("runtime session limit must be between 1 and 200")
        if self.kind not in {"default", "sub_agent", "any"}:
            raise ValueError("runtime session kind is invalid")
        if self.cursor is not None and len(self.cursor) > 256:
            raise ValueError("runtime session cursor is too long")
        if self.provider_project_ref is not None and len(self.provider_project_ref) > 256:
            raise ValueError("runtime provider project ref is too long")


class ManagedSessionBinding(BaseModel):
    """OC-owned relationship only; Provider live state is intentionally absent."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.runtime-session-binding/1"] = "oc.runtime-session-binding/1"
    binding_id: str = Field(pattern=r"^rtb_[a-f0-9]{32}$")
    owner_ref: str = Field(min_length=3, max_length=256)
    provider: Literal["omnigent"] = "omnigent"
    provider_session_ref: str = Field(pattern=_PROVIDER_REF_PATTERN)
    origin: Literal["automated", "manual-bound", "reconciled"]
    project_ref: str | None = Field(default=None, max_length=256)
    workitem_ref: str | None = Field(default=None, max_length=256)
    card_ref: str | None = Field(default=None, max_length=256)
    role_ref: str | None = Field(default=None, max_length=256)
    conversation_ref: str | None = Field(default=None, max_length=256)
    executor_kind: str = Field(min_length=1, max_length=128)
    placement: dict = Field(default_factory=dict)
    autonomy: str = Field(default="interactive", max_length=64)
    agent_spec_revision: str | None = Field(default=None, max_length=128)
    policy_revision: str | None = Field(default=None, max_length=128)
    provider_agent_ref: str | None = Field(default=None, pattern=_PROVIDER_REF_PATTERN)
    provider_agent_version: int | None = Field(default=None, ge=1)
    agent_bundle_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    idempotency_key: str = Field(min_length=1, max_length=256)
    relationship: Literal["requested", "bound", "released", "gone"] = "bound"
    last_control_receipt: dict | None = None
    revision: int = Field(default=1, ge=1)
    created_at: str
    released_at: str | None = None

    @field_validator("project_ref")
    @classmethod
    def project_shape(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("project://"):
            raise ValueError("project_ref must use project://")
        return value

    @field_validator("placement")
    @classmethod
    def placement_is_relationship_only(cls, value: dict) -> dict:
        """Keep Provider placement identity, never runtime filesystem facts."""
        if set(value) - {"provider_host_ref"}:
            raise ValueError("runtime binding placement only allows provider_host_ref")
        host_ref = value.get("provider_host_ref")
        if host_ref is not None and (
            not isinstance(host_ref, str)
            or not re.fullmatch(_PROVIDER_REF_PATTERN, host_ref.strip())
        ):
            raise ValueError("runtime binding provider_host_ref is invalid")
        return {"provider_host_ref": host_ref.strip()} if host_ref is not None else {}


class RuntimeHostLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.runtime-host-link/1"] = "oc.runtime-host-link/1"
    owner_ref: str = Field(min_length=3, max_length=256)
    provider: Literal["omnigent"] = "omnigent"
    provider_host_ref: str = Field(pattern=_PROVIDER_REF_PATTERN)
    machine_ref: str = Field(pattern=r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
    paired_by: str = Field(min_length=3, max_length=256)
    created_at: str
    revision: int = Field(default=1, ge=1)


class RuntimeOrchestrationStep(BaseModel):
    """One immutable, content-free result edge in a multi-Session flow."""

    model_config = ConfigDict(extra="forbid")

    step_key: str = Field(pattern=r"^[a-z][a-z0-9._-]{0,63}$")
    kind: Literal["developer", "reviewer", "fixer"]
    role_ref: str = Field(pattern=r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    binding_id: str = Field(pattern=r"^rtb_[a-f0-9]{32}$")
    parent_step_key: str | None = Field(
        default=None, pattern=r"^[a-z][a-z0-9._-]{0,63}$",
    )
    attempt: int = Field(default=1, ge=1, le=20)
    outcome: Literal["produced", "accepted", "changes-requested", "failed", "cancelled"]
    evidence_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    observed_at: str

    @model_validator(mode="after")
    def outcome_matches_role(self) -> "RuntimeOrchestrationStep":
        allowed = {
            "developer": {"produced", "failed", "cancelled"},
            "reviewer": {"accepted", "changes-requested", "failed", "cancelled"},
            "fixer": {"produced", "failed", "cancelled"},
        }
        if self.outcome not in allowed[self.kind]:
            raise ValueError("runtime orchestration outcome is invalid for this step kind")
        return self


class RuntimeSessionOrchestration(BaseModel):
    """OC-owned business ordering; Prefect and Omnigent keep live execution truth."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.runtime-session-orchestration/1"] = (
        "oc.runtime-session-orchestration/1"
    )
    orchestration_id: str = Field(pattern=r"^rto_[a-f0-9]{32}$")
    owner_ref: str = Field(min_length=3, max_length=256)
    project_ref: str = Field(pattern=r"^project://[A-Za-z0-9][A-Za-z0-9._~/-]{0,246}$")
    workitem_ref: str = Field(pattern=r"^workitem://[A-Za-z0-9][A-Za-z0-9._~/-]{0,245}$")
    card_ref: str = Field(pattern=r"^card://[A-Za-z0-9][A-Za-z0-9._~:/-]{0,249}$")
    developer_role_ref: str = Field(pattern=r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    reviewer_role_ref: str = Field(pattern=r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    fixer_role_ref: str = Field(pattern=r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")
    max_fixer_rounds: int = Field(default=1, ge=0, le=5)
    state: Literal["active", "review-accepted", "workitem-accepted", "failed"] = "active"
    relationship: Literal["active", "released"] = "active"
    steps: list[RuntimeOrchestrationStep] = Field(default_factory=list, max_length=64)
    workitem_acceptance_ref: str | None = Field(
        default=None, pattern=r"^record://[A-Za-z0-9][A-Za-z0-9._~:/-]{0,247}$",
    )
    idempotency_key: str = Field(min_length=1, max_length=256)
    revision: int = Field(default=1, ge=1)
    created_at: str
    updated_at: str
    released_at: str | None = None

    @model_validator(mode="after")
    def graph_is_ordered_and_bounded(self) -> "RuntimeSessionOrchestration":
        by_key: dict[str, RuntimeOrchestrationStep] = {}
        bindings: set[str] = set()
        expected_attempts = {"developer": 0, "reviewer": 0, "fixer": 0}
        for step in self.steps:
            if step.step_key in by_key or step.binding_id in bindings:
                raise ValueError("runtime orchestration step and binding identities must be unique")
            expected_attempts[step.kind] += 1
            if step.attempt != expected_attempts[step.kind]:
                raise ValueError("runtime orchestration attempts must be contiguous per kind")
            expected_role = {
                "developer": self.developer_role_ref,
                "reviewer": self.reviewer_role_ref,
                "fixer": self.fixer_role_ref,
            }[step.kind]
            if step.role_ref != expected_role:
                raise ValueError("runtime orchestration step role disagrees with its plan")
            parent = by_key.get(step.parent_step_key or "")
            if step.kind == "developer":
                if step.parent_step_key is not None:
                    raise ValueError("developer step cannot have a parent")
                previous = [row for row in by_key.values() if row.kind == "developer"]
                if previous and previous[-1].outcome not in {"failed", "cancelled"}:
                    raise ValueError("developer retry requires a failed prior attempt")
            elif step.kind == "reviewer":
                if parent is None or parent.kind not in {"developer", "fixer"} or parent.outcome != "produced":
                    raise ValueError("reviewer must follow produced developer/fixer evidence")
            elif parent is None or parent.kind != "reviewer" or parent.outcome != "changes-requested":
                raise ValueError("fixer must follow a reviewer changes-requested decision")
            by_key[step.step_key] = step
            bindings.add(step.binding_id)
        fixer_rounds = {
            step.parent_step_key for step in self.steps if step.kind == "fixer"
        }
        if len(fixer_rounds) > self.max_fixer_rounds:
            raise ValueError("runtime orchestration exceeded its fixer-round ceiling")
        accepted = bool(self.steps and self.steps[-1].kind == "reviewer"
                        and self.steps[-1].outcome == "accepted")
        if self.state in {"review-accepted", "workitem-accepted"} and not accepted:
            raise ValueError("runtime orchestration acceptance requires the latest reviewer decision")
        if self.state == "workitem-accepted" and self.workitem_acceptance_ref is None:
            raise ValueError("WorkItem acceptance requires an independent OC receipt")
        if self.workitem_acceptance_ref is not None and self.state != "workitem-accepted":
            raise ValueError("WorkItem acceptance receipt cannot imply another state")
        if self.relationship == "released" and self.released_at is None:
            raise ValueError("released runtime orchestration requires released_at")
        if self.relationship == "active" and self.released_at is not None:
            raise ValueError("active runtime orchestration cannot have released_at")
        return self


class RuntimeCreateIntent(BaseModel):
    """Ephemeral create input; workspace/message are never persisted in OC."""

    model_config = ConfigDict(extra="forbid")

    provider_agent_ref: str | None = Field(default=None, max_length=256)
    executor_kind: str = Field(min_length=1, max_length=128)
    title: str | None = Field(default=None, max_length=200)
    provider_host_ref: str | None = Field(default=None, pattern=_PROVIDER_REF_PATTERN)
    workspace: str | None = Field(default=None, max_length=4096)
    model_override: str | None = Field(default=None, max_length=256)
    reasoning_effort: str | None = Field(default=None, max_length=64)
    initial_message: str | None = Field(default=None, min_length=1, max_length=131_072)
    # Ephemeral upload bytes are deliberately excluded from durable intent
    # serialization. Their digest and semantic revision remain in the intent.
    agent_bundle: bytes | None = Field(default=None, exclude=True, max_length=2 * 1024 * 1024)
    agent_bundle_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    agent_spec_revision: str | None = Field(
        default=None, pattern=r"^omnigent-agent-spec/1:[a-f0-9]{64}$",
    )
    agent_policy_revision: str | None = Field(
        default=None, pattern=r"^oc-tool-policy/1:[a-f0-9]{64}$",
    )

    @field_validator("workspace")
    @classmethod
    def external_workspace_is_absolute(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("/"):
            raise ValueError("external Host workspace must be absolute")
        return value

    @model_validator(mode="after")
    def external_host_and_workspace_are_paired(self) -> "RuntimeCreateIntent":
        if self.agent_bundle is None and (
            (self.provider_host_ref is None) != (self.workspace is None)
        ):
            raise ValueError("external Host create requires both provider_host_ref and workspace")
        if self.agent_bundle is not None:
            digest = hashlib.sha256(self.agent_bundle).hexdigest()
            if digest != self.agent_bundle_sha256:
                raise ValueError("Agent bundle digest does not match upload bytes")
            if not self.agent_spec_revision or not self.agent_policy_revision:
                raise ValueError("bundled create requires AgentSpec and policy revisions")
        elif self.agent_bundle_sha256 is not None:
            raise ValueError("Agent bundle digest requires upload bytes")
        elif self.provider_agent_ref is None:
            raise ValueError("create requires either an Agent bundle or provider_agent_ref")
        return self


class RuntimeSessionIntent(BaseModel):
    """Durable exactly-once reservation; contains a digest, never create secrets/paths."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.runtime-session-intent/1"] = "oc.runtime-session-intent/1"
    owner_ref: str = Field(min_length=3, max_length=256)
    idempotency_key: str = Field(min_length=1, max_length=256)
    intent_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    provider: Literal["omnigent"] = "omnigent"
    state: Literal["requested", "created", "bound", "failed"] = "requested"
    # Missing on pre-M5 documents means the old implementation may already
    # have sent a create request.  Default unknown is deliberately fail-closed;
    # newly reserved intents always set reserved explicitly.
    dispatch_state: Literal["reserved", "dispatching", "committed", "unknown"] = "unknown"
    provider_session_ref: str | None = Field(default=None, pattern=_PROVIDER_REF_PATTERN)
    binding_id: str | None = Field(default=None, pattern=r"^rtb_[a-f0-9]{32}$")
    provider_agent_ref: str | None = Field(default=None, pattern=_PROVIDER_REF_PATTERN)
    provider_agent_version: int | None = Field(default=None, ge=1)
    agent_bundle_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    binding_draft: dict = Field(default_factory=dict)
    revision: int = Field(default=1, ge=1)
    created_at: str
    updated_at: str
    last_error_code: str | None = Field(default=None, max_length=64)


class RuntimeChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    model_override: str | None = Field(default=None, max_length=256)
    reasoning_effort: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def at_least_one_change(self) -> "RuntimeChanges":
        if not self.model_fields_set:
            raise ValueError("at least one runtime Session change is required")
        return self


__all__ = [
    "Availability", "RuntimeCapabilities", "RuntimeHarnessView", "RuntimeHostView",
    "ManagedSessionBinding", "RuntimeChanges", "RuntimeCreatedSession", "RuntimeCreateIntent", "RuntimeHostLink", "RuntimeSessionIntent",
    "RuntimeOrchestrationStep", "RuntimeSessionOrchestration", "RuntimeSessionQuery",
    "RuntimeSessionUsageView", "RuntimeSessionView",
]
