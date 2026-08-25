"""Request identity facts consumed by Execution policies."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ExecutionActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()


__all__ = ["ExecutionActor"]
