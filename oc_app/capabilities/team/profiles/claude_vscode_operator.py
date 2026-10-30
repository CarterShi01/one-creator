from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile


class ClaudeVscodeOperator(Profile):
    """Claude execution identity for the daily Windows workspace channel."""

    hand = CLAUDE_CODE
    division = "operations/automation"

    def __init__(self) -> None:
        super().__init__(
            name="claude-vscode-operator",
            description=(
                "Windows 工作区 Claude 自动执行员:在日常 VS Code 工作区对应的 OC-owned "
                "Claude 运行时执行 automatic Task；与后台 Claude SDK 通道保持显式可区分。"
            ),
            instructions=bodies.profile("claude-vscode-operator"),
        )


__all__ = ["ClaudeVscodeOperator"]
