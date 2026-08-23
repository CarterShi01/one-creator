from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.knowledge import Research
from ..skills.product import Productivity


class Sales(Profile):
    hand = CLAUDE_CODE
    division = "gtm-sales"
    model = "tc-code"
    plugins = ("anthropics-skills/document-skills", "knowledge-work/sales")

    def __init__(self) -> None:
        super().__init__(
            name="sales",
            description="销售/BD:合作线索、商务方案草稿(对外承诺=人工门)",
            instructions=bodies.profile("sales"),
            skills=[
                Productivity(),
                Research(),
            ],
        )


__all__ = ["Sales"]
