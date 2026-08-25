from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WorkspaceActor:
    principal_id: str
    allowed_projects: tuple[str, ...] = ()
    founder: bool = False


__all__ = ["WorkspaceActor"]
