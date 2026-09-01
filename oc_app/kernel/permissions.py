"""Dependency-free named capability checks shared by OC App domains."""

from __future__ import annotations

from collections.abc import Iterable


class PermissionRequired(PermissionError):
    """The authenticated caller lacks one named product capability."""

    def __init__(self, permission: str) -> None:
        self.permission = str(permission or "").strip()
        super().__init__(f"permission_required:{self.permission}")


def require_permission(permissions: Iterable[str], permission: str) -> str:
    required = str(permission or "").strip()
    if not required or required not in frozenset(str(item) for item in permissions):
        raise PermissionRequired(required)
    return required


__all__ = ["PermissionRequired", "require_permission"]
