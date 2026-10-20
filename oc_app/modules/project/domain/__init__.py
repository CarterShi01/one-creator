"""Pure Project aggregate and lifecycle rules."""

from .features import ProjectFeatures, default_project_features
from .document_policy import (
    DOCUMENT_GENRES, GenreDocumentPolicy, ProjectDocumentPolicy, default_document_policy,
)
from .entities import Project, Tag
from .errors import ProjectDomainError
from .workspace import ProjectWorkspace, WorkspaceInstance, workspace_ref
from .knowledge_promotion import KnowledgePromotion

__all__ = [
    "DOCUMENT_GENRES", "GenreDocumentPolicy", "ProjectDocumentPolicy", "default_document_policy",
    "ProjectFeatures",
    "Project",
    "Tag",
    "ProjectDomainError",
    "ProjectWorkspace",
    "WorkspaceInstance",
    "KnowledgePromotion",
    "workspace_ref",
    "default_project_features",
]
