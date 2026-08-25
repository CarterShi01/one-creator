from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuditActor:
    owner_ref: str


__all__ = ["AuditActor"]
