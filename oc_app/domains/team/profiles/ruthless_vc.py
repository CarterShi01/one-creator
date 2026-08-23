from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile


class RuthlessVc(Profile):
    hand = CLAUDE_CODE
    division = "leadership"
    model = "tc-code"
    project = "idea-factory"
    plugins = ("anthropics-skills/document-skills",)

    def __init__(self) -> None:
        super().__init__(
            name="ruthless-vc",
            description="毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病",
            instructions=bodies.profile("ruthless-vc"),
        )


__all__ = ["RuthlessVc"]
