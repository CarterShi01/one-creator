"""Versioned Context configuration shared by business modules.

This is persisted policy, not the ContextPack compiler and not a host adapter.
"""

from __future__ import annotations

import os
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


Token = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]
NonNegativeInt = Annotated[int, Field(ge=0)]


class ContextValue(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ContextEnvironment(ContextValue):
    session_policy: Literal["current", "none"] = "current"
    memory_scopes: list[Literal["principal", "project"]] = Field(default_factory=list)
    desk_policy: Literal["none", "explicit-refs"] = "none"
    notebook_policy: Literal["none", "explicit-refs"] = "none"
    inheritance: list[Literal["project", "goals", "workitem"]] = Field(default_factory=list)
    explicit_refs: list[str] = Field(default_factory=list)

    @field_validator("memory_scopes", "inheritance", "explicit_refs")
    @classmethod
    def unique(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("context lists cannot contain duplicate values")
        return values

    @field_validator("explicit_refs")
    @classmethod
    def stable_refs(cls, values: list[str]) -> list[str]:
        for value in values:
            _stable_uri(value)
        return values


class ContextBinding(ContextValue):
    id: Token
    kind: Token
    ref: str | None = None
    operation: Token | None = None
    required: bool | None = None
    disabled: bool | None = None
    audience: list[Literal["user", "assistant"]] | None = None
    budget: NonNegativeInt | None = None

    @field_validator("ref")
    @classmethod
    def stable_ref(cls, value: str | None) -> str | None:
        if value is not None:
            _stable_uri(value)
        return value

    @model_validator(mode="after")
    def enabled_if_required(self) -> "ContextBinding":
        if self.required and self.disabled:
            raise ValueError("a required context binding cannot be disabled")
        return self


class ContextConfig(ContextValue):
    version: Literal[1] = 1
    environment: ContextEnvironment = Field(default_factory=ContextEnvironment)
    sources: list[ContextBinding] = Field(default_factory=list)
    sinks: list[ContextBinding] = Field(default_factory=list)
    channels: list[ContextBinding] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_binding_ids(self) -> "ContextConfig":
        for label in ("sources", "sinks", "channels"):
            ids = [binding.id for binding in getattr(self, label)]
            if len(ids) != len(set(ids)):
                raise ValueError(f"context.{label} contains duplicate ids")
        return self


def _stable_uri(value: Any) -> None:
    if not isinstance(value, str) or not value or os.path.isabs(value) or value.startswith(("./", "../")):
        raise ValueError("context ref must be a stable URI")
    parsed = urlparse(value)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError("context ref must be a stable URI")


#: The one cross-host inheritance table.  Each context-enabled host may only
#: inherit the scopes listed here; the rule lives once so every domain's compile
#: and write paths enforce the same invariant instead of re-deriving it.  A host
#: not in the table is unconstrained.
HOST_INHERITANCE: dict[str, frozenset[str]] = {
    "goal": frozenset({"project"}),
    "project": frozenset({"goals"}),
    "workitem": frozenset({"project", "goals"}),
}


def validate_host(host_kind: str, environment: ContextEnvironment) -> None:
    """Reject inheritance scopes a host is not allowed to carry."""
    allowed = HOST_INHERITANCE.get(host_kind)
    if allowed is None:
        return
    extra = sorted(set(environment.inheritance) - allowed)
    if extra:
        raise ValueError(f"{host_kind} context cannot inherit: {extra}")


__all__ = ["ContextBinding", "ContextConfig", "ContextEnvironment", "HOST_INHERITANCE", "validate_host"]
