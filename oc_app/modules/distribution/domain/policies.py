"""Distribution access invariants."""

from typing import Protocol


class DistributionActorLike(Protocol):
    actor_ref: str
    may_read: bool


def require_read(actor: DistributionActorLike) -> None:
    if not actor.may_read:
        raise PermissionError("distribution_read_forbidden")


__all__ = ["require_read"]
