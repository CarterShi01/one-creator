"""Optional Team governance port; SQL drafts own receipts, never a live graph."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Protocol


class ManagedTeamAuthoring(Protocol):
    """Trusted native adapter; author input is only a registered proposal ID.

    Reviews are detached exact subjects, not serialized native Preview handles.
    All methods refresh source/registry/identity/policy evidence. Receipt lookup
    must precede re-preview after an uncertain append or process restart.
    """

    def require_actor(self, principal_id: str) -> None: ...
    def set_change_recorder(self, recorder: Callable[..., dict] | None) -> None: ...
    def review(self, draft: Mapping[str, object], proposal_id: str) -> dict: ...
    def approve(self, draft: Mapping[str, object], review: Mapping[str, object],
                *, reviewed_digest: str, approval_ref: str,
                release_approval_ref: str) -> None: ...
    def commit(self, draft: Mapping[str, object], review: Mapping[str, object],
               *, approval_ref: str) -> dict: ...
    def request_release(self, draft: Mapping[str, object], review: Mapping[str, object],
                        *, approval_ref: str) -> dict: ...
    def status(self, review: Mapping[str, object]) -> dict: ...


def require_managed(port: ManagedTeamAuthoring | None) -> ManagedTeamAuthoring:
    if port is None:
        raise ValueError("managed_team_authoring_unavailable")
    return port


__all__ = ["ManagedTeamAuthoring", "require_managed"]
