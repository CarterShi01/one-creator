"""Team Profile catalog and runtime state ports."""

from typing import Protocol

from ..api.types import HandDescriptor, ProfileDescriptor


class ProfileCatalog(Protocol):
    def profiles(self) -> tuple[ProfileDescriptor, ...]: ...
    def hands(self) -> tuple[HandDescriptor, ...]: ...
    def profile_body(self, name: str) -> bytes | None: ...
    def skill_body(self, name: str) -> bytes | None: ...


class DraftRepository(Protocol):
    def rows(self) -> list[dict]: ...
    def save(self, rows: list[dict]) -> None: ...


__all__ = ["DraftRepository", "ProfileCatalog"]
