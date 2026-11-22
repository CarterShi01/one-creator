"""Crafts for turning scattered material into something usable."""
from __future__ import annotations

from contexture import Skill

from .. import bodies


class Research(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="research",
            description="产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。",
            instructions=bodies.skill("research"),
        )


__all__ = ["Research"]
