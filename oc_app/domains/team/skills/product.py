"""Crafts for deciding what is worth building."""
from __future__ import annotations

from contexture import Skill

from .. import bodies


class WriteAPrd(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="write-prd",
            description="把零散需求与对话蒸馏成一份可被决策与实现的 PRD，作为后续设计与 ADR 的产品锚点。",
            instructions=bodies.skill("write-prd"),
        )


class Productivity(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="productivity",
            description="幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。",
            instructions=bodies.skill("productivity"),
        )


class Creative(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="creative",
            description="写给人看的东西：先定读者的处境，具体压过形容，一篇一个意思。",
            instructions=bodies.skill("creative"),
        )


__all__ = ["Creative", "Productivity", "WriteAPrd"]
