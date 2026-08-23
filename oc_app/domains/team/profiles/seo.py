from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile
from ..skills.knowledge import Research
from ..skills.product import Productivity


class Seo(Profile):
    hand = CLAUDE_CODE
    division = "gtm-marketing"
    model = "tc-code"
    plugins = ("anthropics-skills/document-skills", "aso/aso-skills", "seo-geo/seo-geo")

    def __init__(self) -> None:
        super().__init__(
            name="seo",
            description="SEO/ASO:搜索/应用商店排名、竞品排名变化、关键词、内容结构与优化",
            instructions=bodies.profile("seo"),
            skills=[
                Productivity(),
                Research(),
            ],
        )


__all__ = ["Seo"]
