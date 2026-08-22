"""Activity's two observations, separated from the durable business objects."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


_SLUG = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
_NODE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,126}[A-Za-z0-9]$")


class AgentNode(BaseModel):
    """Last reported presence of a runner or an interactive execution seat."""

    model_config = ConfigDict(extra="forbid")

    node_id: str
    kind: Literal["runner", "interactive"] = "runner"
    driver: str = Field(default="", max_length=80)
    executor: str = Field(default="", max_length=80)
    hand_ref: str | None = Field(default=None, pattern=rf"^hand://{_SLUG}$")
    machine_ref: str | None = Field(default=None, pattern=rf"^machine://{_SLUG}$")
    projects: list[str] = Field(default_factory=list, max_length=100)
    project: str | None = Field(default=None, pattern=rf"^{_SLUG}$")
    capacity: int = Field(default=0, ge=0, le=64)
    active: int = Field(default=0, ge=0, le=64)
    health: Literal["ok", "degraded", "blocked", "unknown"] = "unknown"
    renew_errors: int = Field(default=0, ge=0)
    last_error: str = Field(default="", max_length=500)
    last_seen: str
    updated_at: str

    @field_validator("node_id")
    @classmethod
    def node_identifier_is_stable(cls, value: str) -> str:
        if not _NODE_ID.fullmatch(value):
            raise ValueError("invalid node_id")
        return value

    @field_validator("projects")
    @classmethod
    def projects_are_unique_slugs(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)) or any(not re.fullmatch(_SLUG, value) for value in values):
            raise ValueError("projects must be unique project slugs")
        return values

    @model_validator(mode="after")
    def seat_semantics_hold(self) -> "AgentNode":
        if self.kind == "interactive" and self.capacity:
            raise ValueError("interactive seat must report capacity 0")
        if self.kind == "runner" and self.project:
            raise ValueError("runner presence cannot claim a current project")
        return self


class Sighting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=128)
    engine: Literal["claude-code", "codex", "hermes", "unknown"]
    cwd: str = Field(min_length=1, max_length=1024)
    repo_root: str = Field(min_length=1, max_length=1024)
    git_branch: str | None = Field(default=None, max_length=200)
    project: str | None = Field(default=None, pattern=rf"^{_SLUG}$")
    first_at: str = Field(min_length=1, max_length=64)
    last_at: str = Field(min_length=1, max_length=64)
    turns: int = Field(ge=0)
    size_bytes: int = Field(ge=0)
    head_line: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def anchored_activity_has_no_body_hint(self) -> "Sighting":
        if self.project and self.head_line:
            raise ValueError("anchored sessions must not carry head_line")
        return self


class Dismissal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repo_root: str = Field(min_length=1, max_length=1024)
    reason: str | None = Field(default=None, max_length=400)
    at: str = Field(min_length=1, max_length=64)


class MachineActivity(BaseModel):
    """One machine's replaceable session inventory and durable dismissals."""

    model_config = ConfigDict(extra="forbid")

    machine: str = Field(pattern=rf"^{_SLUG}$")
    machine_ref: str = Field(pattern=rf"^machine://{_SLUG}$")
    sightings: list[Sighting] = Field(default_factory=list, max_length=500)
    dismissals: list[Dismissal] = Field(default_factory=list, max_length=500)
    scanned_at: str
    updated_at: str

    @model_validator(mode="after")
    def session_ids_and_dismissals_are_unique(self) -> "MachineActivity":
        ids = [item.session_id for item in self.sightings]
        roots = [item.repo_root for item in self.dismissals]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate session_id in one machine scan")
        if len(roots) != len(set(roots)):
            raise ValueError("dismissals must be unique by repo_root")
        return self


__all__ = ["AgentNode", "Dismissal", "MachineActivity", "Sighting"]
