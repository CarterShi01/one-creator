from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ActivityActor:
    principal_id: str


__all__ = ["ActivityActor"]
