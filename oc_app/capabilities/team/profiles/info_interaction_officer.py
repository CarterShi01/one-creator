from __future__ import annotations

from .. import bodies
from ..hands import HERMES
from ..profile import Profile


class InfoInteractionOfficer(Profile):
    hand = HERMES
    division = "meta"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="info-interaction-officer",
            description="Information Hermes 的固定决策 Profile：经 Information Role 处理 IM、信息流和 webhook。",
            instructions=bodies.profile("info-interaction-officer"),
        )


__all__ = ["InfoInteractionOfficer"]
