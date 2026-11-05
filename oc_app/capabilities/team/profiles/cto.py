from __future__ import annotations

from .. import bodies
from ..hands import EXTERNAL_AGENT
from ..profile import Profile
from ..skills.orchestration import KanbanOrchestrator


class Cto(Profile):
    hand = EXTERNAL_AGENT
    division = "leadership"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="cto",
            description="路由型总指挥：把目标拆成别人能领走的任务图，按能力派活，升级与日报。自己不执行，不合并。",
            instructions=bodies.profile("cto"),
            skills=[
                KanbanOrchestrator(),
            ],
        )


__all__ = ["Cto"]
