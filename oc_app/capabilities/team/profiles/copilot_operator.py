from __future__ import annotations

from .. import bodies
from ..hands import COPILOT
from ..profile import Profile


class CopilotOperator(Profile):
    """Business identity for automatic execution on the Copilot runtime.

    A dedicated identity rather than a second Hand on an existing one: the
    Hand is frozen into every automatic Task's snapshot, so widening
    ``automation-operator`` would silently re-route work that was already
    accepted for another runtime.
    """

    hand = COPILOT
    division = "operations/automation"

    def __init__(self) -> None:
        super().__init__(
            name="copilot-operator",
            description=(
                "Copilot 自动执行员:在 Copilot 运行时领取已通过 Project Policy 准入的 Task，"
                "在指定工作区内执行，需要判断或授权时通过 Omnigent 原生 HITL 交还人工。"
            ),
            instructions=bodies.profile("copilot-operator"),
        )


__all__ = ["CopilotOperator"]
