from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile


class SocialMedia(Profile):
    hand = CLAUDE_CODE
    division = "gtm-marketing"
    model = "tc-code"
    plugins = ("anthropics-skills/document-skills", "marketingskills")

    def __init__(self) -> None:
        super().__init__(
            name="social-media",
            description="社媒运营:小红书/抖音/视频号/公众号的发布、评论区互动与回复、种草与社区(中国平台);【不做】跨渠道客服分类与升级(support)",
            instructions=bodies.profile("social-media"),
            uses=("team/content-writer/creative",),
        )


__all__ = ["SocialMedia"]
