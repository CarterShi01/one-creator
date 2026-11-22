"""Small, dependency-free types shared across OC App business modules."""

from .permissions import PermissionRequired, require_permission

__all__ = [
    "PermissionRequired",
    "require_permission",
]
