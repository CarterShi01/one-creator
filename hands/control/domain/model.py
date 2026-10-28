"""Sanitized provider-neutral Omnigent inventory and Task Session inputs."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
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
class RuntimeAgentView(_JsonValue):
    provider: str
    ref: str
    name: str | None
    harness: str | None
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
    workspace_fingerprint: str | None = None
    pending_elicitation_refs: tuple[str, ...] = ()
    collaboration_mode: str | None = None
    availability: Availability = "available"

    @staticmethod
    def fingerprint_workspace(value: object) -> str | None:
        if not isinstance(value, str) or not value.startswith("/"):
            return None
        return hashlib.sha256(value.rstrip("/").encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class RuntimeSessionUsageView(_JsonValue):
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
class RuntimeSessionItemView(_JsonValue):
    """One bounded, sanitized live item read from the Session authority.

    This is deliberately a request-scoped projection, not an OC transcript
    record.  The adapter exposes only progress-relevant text and identifiers.
    """

    provider: str
    session_ref: str
    ref: str | None
    type: str
    role: str | None
    text: str | None
    created_at: int | None
    observed_at: str
    availability: Availability = "available"


@dataclass(frozen=True, slots=True)
class RuntimeElicitationChoiceView(_JsonValue):
    """One sanitized choice in a structured human-input request."""

    label: str
    description: str | None = None


@dataclass(frozen=True, slots=True)
class RuntimeElicitationQuestionView(_JsonValue):
    """A provider-neutral structured question and its response key."""

    id: str
    question: str
    header: str | None
    choices: tuple[RuntimeElicitationChoiceView, ...]
    multi_select: bool
    allows_other: bool
    secret: bool


@dataclass(frozen=True, slots=True)
class RuntimeElicitationView(_JsonValue):
    """A pending human request projected live from Omnigent."""

    provider: str
    session_ref: str
    ref: str
    message: str | None
    choices: tuple[str, ...]
    input_mode: str | None
    observed_at: str
    questions: tuple[RuntimeElicitationQuestionView, ...] = ()
    content_preview: str | None = None
    availability: Availability = "available"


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


class RuntimeCreateIntent(BaseModel):
    """Ephemeral registered-Agent Session creation input."""

    model_config = ConfigDict(extra="forbid")

    provider_agent_ref: str = Field(pattern=_PROVIDER_REF_PATTERN)
    executor_kind: str = Field(min_length=1, max_length=128)
    title: str | None = Field(default=None, max_length=200)
    provider_host_ref: str | None = Field(default=None, pattern=_PROVIDER_REF_PATTERN)
    workspace: str | None = Field(default=None, max_length=4096)
    model_override: str | None = Field(default=None, max_length=256)
    reasoning_effort: str | None = Field(default=None, max_length=64)
    initial_message: str | None = Field(default=None, min_length=1, max_length=131_072)
    labels: dict[str, str] = Field(default_factory=dict)

    @field_validator("labels")
    @classmethod
    def labels_are_bounded_refs(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 16:
            raise ValueError("runtime create labels exceed the bound")
        for key, item in value.items():
            if not key.startswith("oc.") or len(key) > 64 or len(item) > 256:
                raise ValueError("runtime create labels must be bounded OC metadata")
        return value

    @field_validator("workspace")
    @classmethod
    def external_workspace_is_absolute(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("/"):
            raise ValueError("external Host workspace must be absolute")
        return value

    @model_validator(mode="after")
    def external_host_and_workspace_are_paired(self) -> "RuntimeCreateIntent":
        if (self.provider_host_ref is None) != (self.workspace is None):
            raise ValueError("external Host create requires both provider_host_ref and workspace")
        return self


__all__ = [
    "Availability", "RuntimeAgentView", "RuntimeCapabilities", "RuntimeCreateIntent",
    "RuntimeHarnessView", "RuntimeHostLink", "RuntimeHostView",
    "RuntimeSessionQuery", "RuntimeSessionUsageView", "RuntimeSessionView",
    "RuntimeSessionItemView", "RuntimeElicitationView",
]
