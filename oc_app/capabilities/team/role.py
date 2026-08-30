"""Contexture-native Team declaration root."""

from contexture import Role

from .declarations import ROSTER
from .ops import Ops


class Team(Role):
    def __init__(self) -> None:
        super().__init__(name="team",
            description="谁来做：业务身份、它们会什么、够得到什么。",
            instructions=("每个 Profile 子节点本身就是 Contexture Role 声明，不复制为业务实体。"
                          "声明 DraftDecision 位于 ops；Task 自动领取由 Automation Policy 管理。"),
            children=[*(factory() for factory in ROSTER), Ops()])


__all__ = ["Team"]
