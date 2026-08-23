from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile


class Mongolist(Profile):
    hand = CLAUDE_CODE
    division = "domain"
    model = "tc-code"
    project = "monge-ai"
    plugins = ("anthropics-skills/document-skills",)

    def __init__(self) -> None:
        super().__init__(
            name="mongolist",
            description="传统蒙文(Hudum)编码/整形/转写专家:Unicode 整形 · FVS/MVS · Menksoft 互操作;编码回归 block merge(仅 monge-ai 投影)",
            instructions=bodies.profile("mongolist"),
        )


__all__ = ["Mongolist"]
