"""Crafts for turning scattered material into something usable."""
from __future__ import annotations

from contexture import Skill

from .. import bodies


class SynthesiseANotebook(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="notebook-synthesis",
            description="读近期与跨库笔记，提炼主题、连接与正在成形的想法，写一篇周复盘。只新增，不改写旧笔记。",
            instructions=bodies.skill("notebook-synthesis"),
        )


class Research(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="research",
            description="产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。",
            instructions=bodies.skill("research"),
        )


class FindingUnknowns(Skill):
    """Promoted from the orphans: a real method that nothing happened to bind.

    Twelve skills had a written procedure and no profile binding them. Eleven
    were duplicated design docs or mining records and do not come across; this
    one is a method, so it is kept and bound where it belongs.
    """

    def __init__(self) -> None:
        super().__init__(
            name="finding-unknowns",
            description="动手之前把没说出口的约束和没意识到的盲区抽出来。按情境取用的速查卡，不是流程。",
            instructions=bodies.skill("finding-unknowns"),
        )


__all__ = ["FindingUnknowns", "Research", "SynthesiseANotebook"]
