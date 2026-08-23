from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.knowledge import Research
from ..skills.product import Productivity


class Finance(Profile):
    hand = CLAUDE_CODE
    division = "ops-finance"
    model = "tc-code"
    plugins = ("anthropics-skills/document-skills", "knowledge-work/finance", "knowledge-work/small-business")

    def __init__(self) -> None:
        super().__init__(
            name="finance",
            description="财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策)",
            instructions=bodies.profile("finance"),
            skills=[
                Productivity(),
                Research(),
            ],
        )


__all__ = ["Finance"]
