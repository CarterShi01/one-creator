"""Contexture-native Team declaration root."""

from contexture import Role

from .actions import action_skills
from .declarations import ROSTER
from .ops import TeamOps


class Team(Role):
    def __init__(self) -> None:
        super().__init__(name="team",
            description="谁来做：业务身份、它们会什么、够得到什么。",
            instructions=("每个 Profile 子节点本身就是 Contexture Role 声明，不复制为业务实体。"
                          "内部 Team 运营沿 ops 的 inspect/discover/develop/govern/operate 渐进披露；"
                          "Task 自动领取仍由 Automation Policy 管理。"),
            children=[*(factory() for factory in ROSTER), TeamOps()],
            skills=action_skills())


__all__ = ["Team"]
