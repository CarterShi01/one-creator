from __future__ import annotations

from .. import bodies
from ..hands import EXTERNAL_AGENT
from ..profile import Profile


class PersonalAssistant(Profile):
    hand = EXTERNAL_AGENT
    division = "meta"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="personal-assistant",
            description="个人助理：可由任一已授权 Agent 显式调用的个人生产力查询角色",
            instructions=bodies.profile("personal-assistant"),
        )


__all__ = ["PersonalAssistant"]
