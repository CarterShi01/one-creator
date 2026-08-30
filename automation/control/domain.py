"""Automation admission policy without a second execution lifecycle."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


_ID = r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$"
_PROJECT = r"^[A-Za-z0-9._~-]{1,128}$"
_AGENT = r"^agent://[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$"


class AutomationLane(BaseModel):
    """A registered Agent plus one logical placement admitted for automation."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.automation-lane/1"] = "oc.automation-lane/1"
    lane_ref: str = Field(pattern=_ID)
    name: str = Field(min_length=1, max_length=160)
    agent_ref: str = Field(pattern=_AGENT)
    placement_selector: str = Field(pattern=_ID)
    status: Literal["enabled", "draining", "disabled"] = "disabled"
    max_concurrency: int = Field(default=1, ge=1, le=128)
    allowed_projects: tuple[str, ...] = ()
    revision: int = Field(default=1, ge=1)
    created_by: str = Field(min_length=1, max_length=256)
    updated_by: str = Field(min_length=1, max_length=256)
    created_at: str
    updated_at: str

    @model_validator(mode="after")
    def validate_projects(self) -> "AutomationLane":
        projects = tuple(dict.fromkeys(self.allowed_projects))
        if projects != self.allowed_projects:
            raise ValueError("allowed_projects must be unique")
        if any(not project or len(project) > 128 for project in projects):
            raise ValueError("allowed_projects contains an invalid Project slug")
        import re
        if any(re.fullmatch(_PROJECT, project) is None for project in projects):
            raise ValueError("allowed_projects contains an invalid Project slug")
        return self


class ProjectAutomationPolicy(BaseModel):
    """Project admission into the single resident Automation Worker."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.project-automation-policy/1"] = (
        "oc.project-automation-policy/1"
    )
    project: str = Field(pattern=_PROJECT)
    enabled: bool = False
    default_lane_ref: str | None = Field(default=None, pattern=_ID)
    allowed_lane_refs: tuple[str, ...] = ()
    max_concurrency: int = Field(default=1, ge=1, le=128)
    revision: int = Field(default=1, ge=1)
    created_by: str = Field(min_length=1, max_length=256)
    updated_by: str = Field(min_length=1, max_length=256)
    created_at: str
    updated_at: str

    @model_validator(mode="after")
    def validate_lanes(self) -> "ProjectAutomationPolicy":
        lanes = tuple(dict.fromkeys(self.allowed_lane_refs))
        if lanes != self.allowed_lane_refs:
            raise ValueError("allowed_lane_refs must be unique")
        if self.default_lane_ref is not None and self.default_lane_ref not in lanes:
            raise ValueError("default_lane_ref must be present in allowed_lane_refs")
        if self.enabled and (not lanes or self.default_lane_ref is None):
            raise ValueError("an enabled Project requires an allowed default Lane")
        return self


__all__ = ["AutomationLane", "ProjectAutomationPolicy"]
