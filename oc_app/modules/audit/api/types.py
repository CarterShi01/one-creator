from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuditActor:
    owner_ref: str
    permissions: frozenset[str] = frozenset()


__all__ = ["AuditActor"]
