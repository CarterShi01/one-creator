"""The one current writable execution workspace for a Project."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ProjectWorkspace(BaseModel):
    """A Project-owned pointer to its current execution Machine and root."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.project-workspace/1"] = "oc.project-workspace/1"
    project: str = Field(pattern=r"^[A-Za-z0-9._~-]{1,128}$")
    machine_ref: str = Field(pattern=r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
    workspace: str = Field(min_length=1, max_length=4096)
    verification: Literal["unverified", "confirmed"] = "unverified"
    root_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    revision: int = Field(default=1, ge=1)
    created_by: str = Field(min_length=3, max_length=256)
    updated_by: str = Field(min_length=3, max_length=256)
    created_at: str
    updated_at: str

    @field_validator("workspace")
    @classmethod
    def workspace_is_a_normalized_absolute_path(cls, value: str) -> str:
        path = str(value).strip()
        if not path.startswith("/") or "\x00" in path or "//" in path:
            raise ValueError("Project workspace must be a normalized absolute path")
        if any(part in {".", ".."} for part in path.split("/")):
            raise ValueError("Project workspace must not contain dot segments")
        return path.rstrip("/") or "/"

    @model_validator(mode="after")
    def confirmed_workspace_has_identity_evidence(self) -> "ProjectWorkspace":
        if self.verification == "confirmed" and self.root_fingerprint is None:
            raise ValueError("a confirmed Project workspace requires a root fingerprint")
        if self.verification == "unverified" and self.root_fingerprint is not None:
            raise ValueError("an unverified Project workspace cannot carry confirmation evidence")
        return self


__all__ = ["ProjectWorkspace"]
