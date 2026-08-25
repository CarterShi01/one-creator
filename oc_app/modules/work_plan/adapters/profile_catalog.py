"""Migration adapter projecting current Contexture Team Profile declarations."""

from __future__ import annotations

from collections.abc import Callable


class DeclaredProfileCatalog:
    def __init__(self, names: Callable[[], set[str]]) -> None:
        self._names = names

    def role_names(self) -> set[str]:
        return set(self._names())


__all__ = ["DeclaredProfileCatalog"]
