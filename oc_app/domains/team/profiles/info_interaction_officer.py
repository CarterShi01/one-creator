from __future__ import annotations

from .. import bodies
from ..hands import HERMES
from ..profile import Profile


class InfoInteractionOfficer(Profile):
    hand = HERMES
    division = "meta"
    model = "tc-code"
    connectors = ("lark", "notion")

    def __init__(self) -> None:
        super().__init__(
            name="info-interaction-officer",
            description="信息交互官：专管外部交互（IM / RSS / webhook）。甄别、闲聊直答，或把规范化后的意图交出去。",
            instructions=bodies.profile("info-interaction-officer"),
        )


__all__ = ["InfoInteractionOfficer"]
