"""Public invocation identity for AgentRun special Hosts and peer modules."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AgentRunActor:
    subject: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()


__all__ = ["AgentRunActor"]
