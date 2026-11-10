from __future__ import annotations

from .. import bodies
from ..hands import PI
from ..profile import Profile


class AutomationOperator(Profile):
    """Business identity for automatic Tasks claimed by a Pi Agent."""

    hand = PI
    division = "operations/automation"
    model = "hy3"

    def __init__(self) -> None:
        super().__init__(
            name="automation-operator",
            description=(
                "自动执行员:领取已通过 Project Policy 准入的 Task，在指定工作区内执行，"
                "需要判断或授权时经 ask-human 交还人工。"
            ),
            instructions=bodies.profile("automation-operator"),
        )


__all__ = ["AutomationOperator"]
