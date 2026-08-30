from __future__ import annotations

from .. import bodies
from ..hands import HERMES
from ..profile import Profile


class PersonalAssistant(Profile):
    hand = HERMES
    division = "meta"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="personal-assistant",
            description="个人助理:可显式调用的个人生产力查询角色；Resident Hermes 自身才是 Cockpit 日常问答的默认身份",
            instructions=bodies.profile("personal-assistant"),
        )


__all__ = ["PersonalAssistant"]
