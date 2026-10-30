from __future__ import annotations

from .. import bodies
from ..hands import COPILOT
from ..profile import Profile


class CopilotVscodeOperator(Profile):
    """Copilot execution identity for the daily Windows workspace channel."""

    hand = COPILOT
    division = "operations/automation"

    def __init__(self) -> None:
        super().__init__(
            name="copilot-vscode-operator",
            description=(
                "Windows 工作区 Copilot 自动执行员:在日常 VS Code 工作区对应的受管运行时"
                "执行 automatic Task；与后台 Copilot 通道保持显式可区分。"
            ),
            instructions=bodies.profile("copilot-vscode-operator"),
        )


__all__ = ["CopilotVscodeOperator"]
