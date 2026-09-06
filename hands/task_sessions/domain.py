from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TaskSessionBinding(BaseModel):
    """A join only; Omnigent remains authority for every live Session fact."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[
        "oc.task-session-binding/1", "oc.task-session-binding/2",
        "oc.task-session-binding/3", "oc.task-session-binding/4",
    ] = "oc.task-session-binding/4"
    binding_id: str = Field(pattern=r"^tsb_[a-f0-9]{32}$")
    project: str = Field(pattern=r"^[A-Za-z0-9._~-]{1,128}$")
    task_id: str = Field(pattern=r"^[0-9]+$")
    provider: str = "omnigent"
    provider_session_ref: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$")
    provider_agent_ref: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$"
    )
    origin: Literal[
        "manual_created", "manual_attached", "automation", "legacy_unknown"
    ] = "legacy_unknown"
    lane_ref: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$"
    )
    lane_revision: int | None = Field(default=None, ge=1)
    runner_ref: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$"
    )
    runner_revision: int | None = Field(default=None, ge=1)
    revision: int = Field(default=1, ge=1)
    collaboration_state: Literal["pending", "active", "legacy_unknown"] = "legacy_unknown"
    collaboration_policy: dict | None = None
    activated_at: str | None = None
    idempotency_key: str = Field(min_length=1, max_length=256)
    created_by: str = Field(min_length=1, max_length=256)
    created_at: str
    released_at: str | None = None


__all__ = ["TaskSessionBinding"]
