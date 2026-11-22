from __future__ import annotations

from .. import bodies
from ..hands import CLAUDE_CODE
from ..profile import Profile


class HumanAgentCoIntent(Profile):
    """Human-owned intent alignment. Its external cointent Tools were removed in 2026-11."""

    hand = CLAUDE_CODE
    division = "engineering"
    model = "tc-code"

    def __init__(self) -> None:
        super().__init__(
            name="HumanAgentCoIntent",
            description=(
                "维护人类意图、代码实际行为与 Agent 实施工作之间的可审查对齐：把代码解释为 "
                "Responsibilities 和 Workflows，维护人类拥有的目标设计，识别当前实现与目标之间的差异，"
                "并形成带版本与证据的实施上下文。不替人决定产品意图，也不直接承担代码实现。"
            ),
            instructions=bodies.profile("HumanAgentCoIntent"),
        )


__all__ = ["HumanAgentCoIntent"]
