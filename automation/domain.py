"""The only OC-owned automation fact: cross-system identities."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AutomationAttemptBinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[
        "oc.automation-attempt-binding/1", "oc.automation-attempt-binding/2"
    ] = (
        "oc.automation-attempt-binding/2"
    )
    attempt_id: str = Field(pattern=r"^pat_[a-f0-9]{32}$")
    project: str = Field(pattern=r"^[A-Za-z0-9._~-]{1,128}$")
    task_id: str = Field(pattern=r"^[0-9]+$")
    task_revision: str = Field(min_length=1, max_length=128)
    prefect_flow_run_ref: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$")
    task_session_binding_id: str | None = Field(
        default=None, pattern=r"^tsb_[a-f0-9]{32}$"
    )
    lane_ref: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$")
    lane_revision: int | None = Field(default=None, ge=1)
    resolved_agent_ref: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$"
    )
    resolved_placement_selector: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$"
    )
    resolved_host_ref: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$"
    )
    control_mode: Literal[
        "automation_control", "takeover_requested", "human_control", "return_requested"
    ] = "automation_control"
    control_revision: int = Field(default=1, ge=1)
    idempotency_key: str = Field(min_length=1, max_length=256)
    created_at: str
    updated_at: str


__all__ = ["AutomationAttemptBinding"]
