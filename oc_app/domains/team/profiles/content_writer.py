from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE, HERMES
from ..profile import Profile
from ..skills.product import Creative


class ContentWriter(Profile):
    hand = CLAUDE_CODE
    division = "gtm-marketing"
    model = "tc-code"
    fallback_hands = (HERMES,)
    plugins = ("anthropics-skills/document-skills", "knowledge-work/brand-voice", "marketingskills")

    def __init__(self) -> None:
        super().__init__(
            name="content-writer",
            description="内容创作:种草/科普/文案内容草稿,品牌嗓音",
            instructions=bodies.profile("content-writer"),
            skills=[
                Creative(),
            ],
        )


__all__ = ["ContentWriter"]
