"""Public Distribution transport-neutral DTOs."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DistributionActor:
    principal_id: str
    actor_ref: str
    may_read: bool = False
    may_write_receipt: bool = False


@dataclass(frozen=True, slots=True)
class DistributionPayload:
    body: bytes
    content_type: str


__all__ = ["DistributionActor", "DistributionPayload"]
