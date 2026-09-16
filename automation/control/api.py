"""Public Automation Control application types."""

from typing import Protocol, runtime_checkable

from .application import AutomationControlActor, AutomationControlApplication
from .domain import AutomationResolution, AutomationRunner, ProjectAutomationPolicy
from .repository import AutomationControlConflict, AutomationControlRepository


@runtime_checkable
class RuntimeWorkspaceLifecycleAPI(Protocol):
    """Cross-module revocation orchestration shared by HTTP and MCP."""

    def revoke_project_workspace(self, *, project: str, workspace_ref: str,
                                 expected_revision: int, reason: str) -> dict: ...

__all__ = [
    "AutomationControlActor", "AutomationControlApplication",
    "AutomationControlConflict", "AutomationControlRepository",
    "AutomationResolution", "AutomationRunner", "ProjectAutomationPolicy",
    "RuntimeWorkspaceLifecycleAPI",
]
