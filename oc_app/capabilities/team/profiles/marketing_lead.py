from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.knowledge import Research
from ..skills.product import Productivity


class MarketingLead(Profile):
    hand = CLAUDE_CODE
    division = "gtm-marketing"
    model = "tc-code"
    plugins = ("anthropics-skills/document-skills", "knowledge-work/marketing", "marketingskills")

    def __init__(self) -> None:
        super().__init__(
            name="marketing-lead",
            description="营销策略:品牌定位、拉新方向、渠道与活动 campaign 策略草稿(产方向草案,不统筹/不指挥他人)",
            instructions=bodies.profile("marketing-lead"),
            skills=[
                Productivity(),
                Research(),
            ],
        )


__all__ = ["MarketingLead"]
