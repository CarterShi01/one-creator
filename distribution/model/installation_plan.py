"""Pure installation plan. No local mutation occurs while constructing it."""
from dataclasses import dataclass


@dataclass(frozen=True)
class PlannedFile:
    path: str
    body: bytes
    owner: str
    mode: int = 0o644


@dataclass(frozen=True)
class InstallationPlan:
    target: str
    scope: str
    release_digest: str
    profiles: tuple[str, ...]
    files: tuple[PlannedFile, ...]
    mcp_servers: tuple[dict, ...]
    degradations: tuple[dict, ...] = ()


__all__ = ["InstallationPlan", "PlannedFile"]
