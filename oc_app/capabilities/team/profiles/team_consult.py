from __future__ import annotations

from .. import bodies
from ..hands import EXTERNAL_AGENT
from ..profile import Profile


class TeamConsult(Profile):
    hand = EXTERNAL_AGENT
    division = "leadership"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="team-consult",
            description="团队咨询顾问：读实时花名册，给一件事推荐最合适的身份与配套装备，并指出能力缺口。只读，不落卡。",
            instructions=bodies.profile("team-consult"),
        )


__all__ = ["TeamConsult"]
