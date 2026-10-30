"""Automation admission resources; physical Project location stays Project-owned."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from oc_app.modules.project.domain import ProjectWorkspace

_ID = r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$"
_PROJECT = r"^[A-Za-z0-9._~-]{1,128}$"
_AGENT = r"^agent://[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$"
_MACHINE = r"^machine://[a-z0-9][a-z0-9._-]{0,127}$"


class AutomationRunner(BaseModel):
    """One admitted Hand capability on one stable OC Machine.

    ``profile`` is an optional logical execution identity, not physical Task
    placement.  It lets one Machine expose multiple Agents for the same Hand
    without putting an Agent or Runner ref on the Task.  A Profile-specific
    slot wins over the legacy generic Hand slot for that Profile.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.automation-runner/1"] = "oc.automation-runner/1"
    runner_ref: str = Field(pattern=_ID)
    name: str = Field(min_length=1, max_length=160)
    machine_ref: str = Field(pattern=_MACHINE)
    hand: str = Field(pattern=_ID)
    profile: str | None = Field(default=None, pattern=_ID)
    agent_ref: str = Field(pattern=_AGENT)
    status: Literal["enabled", "draining", "disabled"] = "disabled"
    max_concurrency: int = Field(default=1, ge=1, le=128)
    revision: int = Field(default=1, ge=1)
    created_by: str = Field(min_length=1, max_length=256)
    updated_by: str = Field(min_length=1, max_length=256)
    created_at: str
    updated_at: str


class ProjectAutomationPolicy(BaseModel):
    """Project scan admission and its optional default execution slot."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["oc.project-automation-policy/2"] = (
        "oc.project-automation-policy/2"
    )
    project: str = Field(pattern=_PROJECT)
    enabled: bool = False
    max_concurrency: int = Field(default=1, ge=1, le=128)
    default_runner_ref: str | None = Field(default=None, pattern=_ID)
    revision: int = Field(default=1, ge=1)
    created_by: str = Field(min_length=1, max_length=256)
    updated_by: str = Field(min_length=1, max_length=256)
    created_at: str
    updated_at: str


@dataclass(frozen=True, slots=True)
class AutomationResolution:
    """The unique plan-time result of Project Machine × execution slot."""

    runner: AutomationRunner
    workspace: ProjectWorkspace
    assignee: str | None
    hand: str | None
    compatible_harnesses: tuple[str, ...]

    @property
    def runner_ref(self) -> str:
        return self.runner.runner_ref

    @property
    def max_concurrency(self) -> int:
        return self.runner.max_concurrency

    def model_dump(self, mode: str = "python") -> dict:
        return {
            **self.runner.model_dump(mode=mode),
            "project_workspace": self.workspace.model_dump(mode=mode),
            "resolved_assignee": self.assignee,
            "resolved_hand": self.hand,
            "compatible_harnesses": list(self.compatible_harnesses),
        }


__all__ = ["AutomationResolution", "AutomationRunner", "ProjectAutomationPolicy"]
