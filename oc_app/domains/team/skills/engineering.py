"""Crafts every engineering profile shares."""
from __future__ import annotations

from contexture import Skill

from .. import bodies


class SoftwareDevelopment(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="software-development",
            description="在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。",
            instructions=bodies.skill("software-development"),
        )


__all__ = ["SoftwareDevelopment"]
