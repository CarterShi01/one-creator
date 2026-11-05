from __future__ import annotations

from .. import bodies
from ..hands import EXTERNAL_AGENT
from ..profile import Profile
from ..skills.engineering import SoftwareDevelopment
from ..skills.knowledge import Research


class OcRevolution(Profile):
    hand = EXTERNAL_AGENT
    division = "meta"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="oc-revolution",
            description="OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 docs/design/ · docs/adr/ · README · docs/*runboo…",
            instructions=bodies.profile("oc-revolution"),
            skills=[
                Research(),
                SoftwareDevelopment(),
            ],
        )


__all__ = ["OcRevolution"]
