"""Project-owned DTOs for the only local Project binding chain."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProjectBindingManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.project-binding.manifest/1"] = "oc.project-binding.manifest/1"
    ticket_id: str = Field(pattern=r"^pbt_[a-f0-9]{32}$")
    request_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    workflow_ref: str | None = Field(default=None, max_length=300)
    project_ref: str = Field(pattern=r"^project://[a-z0-9][a-z0-9._-]*$")
    project_slug: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    project_revision: int = Field(ge=1)
    project_payload: dict
    project_payload_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    project_cache_body: str
    root_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    machine_ref: str = Field(pattern=r"^machine://[a-z0-9][a-z0-9._-]*$")
    target_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    allowed_relative_paths: list[str]
    expected_state_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    principal_ref: str = Field(pattern=r"^principal://[a-z][a-z0-9-]*$")
    expires_at: str
    manifest_digest: str = Field(pattern=r"^[a-f0-9]{64}$")


class ProjectBindingTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: str = Field(pattern=r"^pbt_[a-f0-9]{32}$")
    ticket_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    owner_ref: str
    state: Literal["issued", "applied", "expired"] = "issued"
    manifest: ProjectBindingManifest
    receipt: dict | None = None
    created_at: str
    updated_at: str


class ProjectBindingReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    receipt_schema: Literal["oc.project-binding.receipt/1"] = Field(
        default="oc.project-binding.receipt/1", alias="schema")
    state: Literal["applied"] = "applied"
    ticket_id: str = Field(pattern=r"^pbt_[a-f0-9]{32}$")
    manifest_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    request_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    project_ref: str = Field(pattern=r"^project://[a-z0-9][a-z0-9._-]*$")
    project_payload_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    root_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    machine_ref: str = Field(pattern=r"^machine://[a-z0-9][a-z0-9._-]*$")
    target_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    expected_state_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    files: dict[str, str]
    receipt_digest: str = Field(pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def files_are_the_closed_binding_projection(self) -> "ProjectBindingReceipt":
        allowed = {".oc/project.json", ".git/info/exclude", ".oc/project"}
        if not {".oc/project.json", ".oc/project"}.issubset(self.files):
            raise ValueError("Project Binding receipt is missing its identity projection")
        if not set(self.files).issubset(allowed):
            raise ValueError("Project Binding receipt contains an unowned path")
        if any(len(value) != 64 or any(char not in "0123456789abcdef" for char in value)
               for value in self.files.values()):
            raise ValueError("Project Binding receipt contains an invalid file digest")
        return self


__all__ = ["ProjectBindingManifest", "ProjectBindingReceipt", "ProjectBindingTicket"]
