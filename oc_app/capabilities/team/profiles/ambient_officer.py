from __future__ import annotations

from .. import bodies
from ..hands import HERMES
from ..profile import Profile
from ..skills.knowledge import Research


class AmbientOfficer(Profile):
    hand = HERMES
    division = "meta"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="ambient-officer",
            description="态势感知官:读创始人手写的物理世界声明文件 founder-ambient/ambient.local.md(人设/工作环境/人际/系统构建环境/投资),关联到他当下要做的事,产…",
            instructions=bodies.profile("ambient-officer"),
            skills=[
                Research(),
            ],
        )


__all__ = ["AmbientOfficer"]
