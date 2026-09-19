from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DeskActor:
    principal_id: str
    allowed_projects: tuple[str, ...] = ()
    founder: bool = False


__all__ = ["DeskActor"]