from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class CockpitActor:
    principal_id: str
    allowed_projects: tuple[str, ...] = ()
    founder: bool = False


class CockpitQueryAPI(Protocol):
    def snapshot(self, actor: CockpitActor) -> dict: ...
    def card_detail(self, board: str, card_id: str, actor: CockpitActor) -> dict | None: ...


__all__ = ["CockpitActor", "CockpitQueryAPI"]
