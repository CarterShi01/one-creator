from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.knowledge import Research
from ..skills.product import Productivity


class Growth(Profile):
    hand = CLAUDE_CODE
    division = "gtm-marketing"
    model = "tc-code"
    plugins = ("anthropics-skills/document-skills", "marketingskills")

    def __init__(self) -> None:
        super().__init__(
            name="growth",
            description="增长执行机制:转化漏斗、老带新裂变路径、留存、可度量增长实验;【不做】品牌/渠道/活动方向草案(marketing-lead)",
            instructions=bodies.profile("growth"),
            skills=[
                Productivity(),
                Research(),
            ],
        )


__all__ = ["Growth"]
