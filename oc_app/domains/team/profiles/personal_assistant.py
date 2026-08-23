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
            description="个人助理:创始人日常闲聊/随手问的默认身份,查个人生产力工具里的内容(如 TicNote 会议记录)、答个人事务类问题",
            instructions=bodies.profile("personal-assistant"),
        )


__all__ = ["PersonalAssistant"]
