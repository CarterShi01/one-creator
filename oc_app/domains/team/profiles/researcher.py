from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE, HERMES
from ..profile import Profile
from ..skills.knowledge import Research


class Researcher(Profile):
    hand = CLAUDE_CODE
    division = "strategy"
    model = "tc-code"
    fallback_hands = (HERMES,)
    plugins = ("anthropics-skills/document-skills",)

    def __init__(self) -> None:
        super().__init__(
            name="researcher",
            description="深度研究:对一个明确问题做多源检索+对抗核验+带引用综合(含市场/竞品/用户调研与分析,已并入 market-researcher),产出独立研究报告;只供证据不替人决策",
            instructions=bodies.profile("researcher"),
            skills=[
                Research(),
            ],
        )


__all__ = ["Researcher"]
