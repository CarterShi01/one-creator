from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MemoryActor:
    principal_id: str
    allowed_projects: tuple[str, ...] = ()
    founder: bool = False
    selected_project: str = ""


__all__ = ["MemoryActor"]
