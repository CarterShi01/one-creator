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


__all__ = ["WriteAPrd"]
