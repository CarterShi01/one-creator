from __future__ import annotations

from .. import bodies
from ..hands import EXTERNAL_AGENT
from ..profile import Profile


class TeamDiscuss(Profile):
    hand = EXTERNAL_AGENT
    division = "leadership"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="team-discuss",
            description="议事主持：中立挑 panel，组织多个身份就一个开放问题轮流辩论，收敛成纪要。不产可执行卡。",
            instructions=bodies.profile("team-discuss"),
        )


__all__ = ["TeamDiscuss"]
