"""Observed workspace instances and the one execution target for a Project."""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def workspace_ref(machine_ref: str, workspace: str) -> str:
    """Return the path-private stable identity of a workspace on one Machine."""
    material = f"{machine_ref}\0{workspace}".encode("utf-8")
    return "workspace://" + hashlib.sha256(material).hexdigest()[:32]


def _normalized_absolute_path(value: str) -> str:
    path = str(value).strip()
    if not path.startswith("/") or "\x00" in path or "//" in path:
        raise ValueError("workspace must be a normalized absolute path")
    if any(part in {".", ".."} for part in path.split("/")):
        raise ValueError("workspace must not contain dot segments")
    return path.rstrip("/") or "/"


class WorkspaceInstance(BaseModel):
    """One explicitly observed development root on one OC Machine."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.workspace-instance/1"] = "oc.workspace-instance/1"
    workspace_ref: str = Field(pattern=r"^workspace://[a-f0-9]{32}$")
    machine_ref: str = Field(pattern=r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
    workspace: str = Field(min_length=1, max_length=4096)
    project: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._~-]{1,128}$")
    root_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    verification: Literal["observed", "bound"] = "observed"
    lifecycle_state: Literal["active", "revoked"] = "active"
    observed_by: Literal["oc-agent", "project-binding", "operator"] = "oc-agent"
    revision: int = Field(default=1, ge=1)
    first_seen_at: str
    last_seen_at: str
    revoked_at: str | None = None
    revoked_by: str | None = Field(default=None, max_length=256)
    revocation_reason: str | None = Field(default=None, max_length=500)

    @field_validator("workspace")
    @classmethod
    def normalize_workspace(cls, value: str) -> str:
        return _normalized_absolute_path(value)

    @model_validator(mode="after")
    def identity_matches_path(self) -> "WorkspaceInstance":
        if self.workspace_ref != workspace_ref(self.machine_ref, self.workspace):
            raise ValueError("workspace ref does not match Machine and path")
        if self.verification == "bound" and self.project is None:
            raise ValueError("a bound workspace requires a Project")
        revocation = (self.revoked_at, self.revoked_by, self.revocation_reason)
        if self.lifecycle_state == "revoked" and not all(revocation):
            raise ValueError("a revoked workspace requires complete revocation evidence")
        if self.lifecycle_state == "active" and any(revocation):
            raise ValueError("an active workspace cannot carry revocation evidence")
        return self


class ProjectWorkspace(BaseModel):
    """A Project-owned pointer to its current execution Machine and root."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.project-workspace/1"] = "oc.project-workspace/1"
    project: str = Field(pattern=r"^[A-Za-z0-9._~-]{1,128}$")
    workspace_ref: str | None = Field(default=None, pattern=r"^workspace://[a-f0-9]{32}$")
    machine_ref: str = Field(pattern=r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
    workspace: str = Field(min_length=1, max_length=4096)
    verification: Literal["unverified", "confirmed"] = "unverified"
    lifecycle_state: Literal["active", "retired"] = "active"
    root_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    revision: int = Field(default=1, ge=1)
    created_by: str = Field(min_length=3, max_length=256)
    updated_by: str = Field(min_length=3, max_length=256)
    created_at: str
    updated_at: str
    retired_at: str | None = None
    retired_by: str | None = Field(default=None, max_length=256)
    retirement_reason: str | None = Field(default=None, max_length=500)

    @field_validator("workspace")
    @classmethod
    def workspace_is_a_normalized_absolute_path(cls, value: str) -> str:
        return _normalized_absolute_path(value)

    @model_validator(mode="after")
    def confirmed_workspace_has_identity_evidence(self) -> "ProjectWorkspace":
        if self.verification == "confirmed" and self.root_fingerprint is None:
            raise ValueError("a confirmed Project workspace requires a root fingerprint")
        if self.verification == "unverified" and self.root_fingerprint is not None:
            raise ValueError("an unverified Project workspace cannot carry confirmation evidence")
        retirement = (self.retired_at, self.retired_by, self.retirement_reason)
        if self.lifecycle_state == "retired" and not all(retirement):
            raise ValueError("a retired Project workspace requires complete retirement evidence")
        if self.lifecycle_state == "active" and any(retirement):
            raise ValueError("an active Project workspace cannot carry retirement evidence")
        return self


__all__ = ["ProjectWorkspace", "WorkspaceInstance", "workspace_ref"]
