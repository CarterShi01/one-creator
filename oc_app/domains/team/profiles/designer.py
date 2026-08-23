from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.design import Diagramming
from ..skills.product import Creative


class Designer(Profile):
    hand = CLAUDE_CODE
    division = "design"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="designer",
            description="UX/UI 设计:交互、视觉、信息架构、可访问性",
            instructions=bodies.profile("designer"),
            skills=[
                Creative(),
                Diagramming(),
            ],
        )


__all__ = ["Designer"]
