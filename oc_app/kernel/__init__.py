"""Small, dependency-free types shared across OC App business modules."""

from .identity import Identifier, Revision
from .permissions import PermissionRequired, require_permission

__all__ = [
    "Identifier",
    "Revision",
    "PermissionRequired",
    "require_permission",
]
