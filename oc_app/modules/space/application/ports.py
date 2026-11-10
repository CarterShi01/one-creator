"""What the Space owner needs from other owners, as narrow request-scoped ports."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol


class SpaceProjects(Protocol):
    """Project owner view, already filtered by the caller's access."""

    def visible(self) -> list[dict[str, Any]]: ...

    def project(self, slug: str) -> dict[str, Any] | None:
        """The Project the caller may read, or None when it does not exist."""

    def create(self, slug: str, changes: Mapping[str, Any]) -> dict[str, Any]: ...

    def upload(self, slug: str, context_path: str, data: bytes,
               expected_etag: str | None) -> dict[str, Any]: ...


class SpaceTeam(Protocol):
    """The author's Team graph nodes in directory form (contexture.directory/v1)."""

    def files(self) -> dict[str, bytes]: ...

    def history(self, *, limit: int) -> list[dict[str, Any]]: ...

    def preview(self, files: Mapping[str, bytes]) -> dict[str, Any]: ...

    def commit(self, files: Mapping[str, bytes]) -> dict[str, Any]: ...


class SpaceWork(Protocol):
    """Read-only task records for ``work/<task>/task.md``."""

    def task_cards(self) -> dict[str, bytes]: ...


class SpaceFolder(Protocol):
    """The physical space folder below the content root (``projects/``, ``work/``, ``.oc/``)."""

    def list(self, path: str) -> list[dict[str, Any]]: ...

    def read(self, path: str, *, byte_budget: int) -> dict[str, Any]: ...

    def walk(self, path: str, *, hidden: bool = False) -> list[str]: ...

    def write(self, path: str, data: bytes, *, actor: str, op: str) -> dict[str, Any]: ...

    def local_path(self) -> str | None: ...


__all__ = ["SpaceFolder", "SpaceProjects", "SpaceTeam", "SpaceWork"]
