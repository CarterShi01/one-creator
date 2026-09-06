"""Pure Project aggregate and lifecycle rules."""

from .features import ProjectFeatures, default_project_features
from .entities import Project
from .errors import ProjectDomainError
from .workspace import ProjectWorkspace, WorkspaceInstance, workspace_ref

__all__ = [
    "ProjectFeatures",
    "Project",
    "ProjectDomainError",
    "ProjectWorkspace",
    "WorkspaceInstance",
    "workspace_ref",
    "default_project_features",
]
