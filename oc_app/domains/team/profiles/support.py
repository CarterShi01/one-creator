from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.product import Productivity


class Support(Profile):
    hand = CLAUDE_CODE
    division = "ops-support"
    model = "tc-code"
    plugins = ("anthropics-skills/document-skills", "knowledge-work/customer-support")

    def __init__(self) -> None:
        super().__init__(
            name="support",
            description="客服:意图分类、回复草稿、升级规则",
            instructions=bodies.profile("support"),
            skills=[
                Productivity(),
            ],
        )


__all__ = ["Support"]
