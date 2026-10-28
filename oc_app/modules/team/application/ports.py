"""Team Profile catalog and runtime state ports."""

from typing import Any, Protocol

from ..api.types import HandDescriptor, ProfileDescriptor


class ProfileCatalog(Protocol):
    def profiles(self) -> tuple[ProfileDescriptor, ...]: ...
    def hands(self) -> tuple[HandDescriptor, ...]: ...
    def profile_body(self, name: str) -> bytes | None: ...
    def skill_body(self, name: str) -> bytes | None: ...


class DraftRepository(Protocol):
    def rows(self) -> list[dict]: ...
    def save(self, rows: list[dict]) -> None: ...


class ExpertComposeWriter(Protocol):
    """Optional service boundary for authoritative Blueprint publication."""

    def submit(self, draft: dict[str, Any], *, actor: str) -> dict[str, Any]: ...
    def decide(
        self,
        value: dict[str, Any],
        *,
        decision: str,
        note: str,
        actor: str,
    ) -> dict[str, Any]: ...


__all__ = ["DraftRepository", "ExpertComposeWriter", "ProfileCatalog"]
